#!/usr/bin/env python3
"""A simple graphical switch for the UFW system firewall."""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk


APP_NAME = "Easy Debian Firewall"
UFW_CONFIG = Path("/etc/ufw/ufw.conf")
UFW_EXECUTABLE = Path("/usr/sbin/ufw")


def read_firewall_state() -> tuple[bool | None, str | None]:
    """Read UFW's configured enabled state without requiring administrator access."""
    try:
        lines = UFW_CONFIG.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as error:
        return None, f"Could not read the firewall settings: {error}"

    for line in lines:
        key, separator, value = line.partition("=")
        if separator and key.strip().upper() == "ENABLED":
            setting = value.strip().strip("\"'").casefold()
            if setting == "yes":
                return True, None
            if setting == "no":
                return False, None
            return None, "The firewall configuration contains an unknown enabled setting."
    return None, "The firewall enabled setting was not found."


class FirewallSwitch:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.enabled: bool | None = None
        self.busy = False
        self.events: queue.Queue[tuple[bool | None, str | None]] = queue.Queue()
        self.enabled_var = tk.BooleanVar(value=False)

        self.root.title(APP_NAME)
        self.root.geometry("660x430")
        self.root.minsize(560, 380)
        self._build_ui()
        self._refresh_status()
        self.root.after(100, self._drain_events)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("FirewallTitle.TLabel", font=("TkDefaultFont", 19, "bold"))
        style.configure("FirewallStatus.TLabel", font=("TkDefaultFont", 15, "bold"))

        outer = ttk.Frame(self.root, padding=22)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        ttk.Label(outer, text=APP_NAME, style="FirewallTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Choose whether the system firewall should protect this computer.",
            wraplength=610,
        ).grid(row=1, column=0, sticky="w", pady=(5, 16))

        state_frame = ttk.LabelFrame(outer, text="Firewall status", padding=(16, 14))
        state_frame.grid(row=2, column=0, sticky="nsew")
        state_frame.columnconfigure(0, weight=1)
        self.status_label = ttk.Label(
            state_frame, text="Checking firewall status…", style="FirewallStatus.TLabel"
        )
        self.status_label.grid(row=0, column=0, sticky="w")
        self.status_detail = ttk.Label(
            state_frame,
            text="",
            wraplength=570,
            justify="left",
        )
        self.status_detail.grid(row=1, column=0, sticky="w", pady=(6, 14))

        self.toggle = ttk.Checkbutton(
            state_frame,
            text="Enable firewall protection",
            variable=self.enabled_var,
            command=self._toggle_firewall,
        )
        self.toggle.grid(row=2, column=0, sticky="w")

        explanation = ttk.LabelFrame(outer, text="What this means", padding=(14, 10))
        explanation.grid(row=3, column=0, sticky="ew", pady=(14, 0))
        ttk.Label(
            explanation,
            text=(
                "When enabled, UFW applies firewall rules to network traffic. With Easy Debian's "
                "default rules, unsolicited incoming connections are blocked and outgoing "
                "connections are allowed. Turning it off removes UFW's rules; other network "
                "protections may still apply."
            ),
            wraplength=590,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        footer = ttk.Frame(outer)
        footer.grid(row=4, column=0, sticky="ew", pady=(14, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, text="Changing this setting requires administrator approval.").grid(
            row=0, column=0, sticky="w"
        )
        self.refresh_button = ttk.Button(
            footer, text="Refresh status", command=self._refresh_status
        )
        self.refresh_button.grid(row=0, column=1, sticky="e")

    def _refresh_status(self) -> None:
        self.enabled, error = read_firewall_state()
        if self.enabled is None:
            self.enabled_var.set(False)
            self.status_label.configure(text="Firewall status unavailable")
            self.status_detail.configure(
                text=error or "The firewall setting could not be read."
            )
        elif self.enabled:
            self.enabled_var.set(True)
            self.status_label.configure(text="Firewall is on")
            self.status_detail.configure(
                text="UFW is enabled and its firewall rules are configured to protect this computer."
            )
        else:
            self.enabled_var.set(False)
            self.status_label.configure(text="Firewall is off")
            self.status_detail.configure(
                text="UFW is disabled, so its rules are not filtering network traffic."
            )
        self._sync_controls()

    def _sync_controls(self) -> None:
        unavailable = self.enabled is None
        state = "disabled" if self.busy or unavailable else "normal"
        self.toggle.configure(state=state)
        self.refresh_button.configure(state="disabled" if self.busy else "normal")

    def _toggle_firewall(self) -> None:
        if self.busy or self.enabled is None:
            self.enabled_var.set(self.enabled is True)
            return

        desired = self.enabled_var.get()
        if desired == self.enabled:
            return

        pkexec = shutil.which("pkexec")
        if not pkexec:
            self.enabled_var.set(self.enabled)
            messagebox.showerror(
                APP_NAME,
                "The desktop administrator authorization service is not available.",
                parent=self.root,
            )
            return
        if not UFW_EXECUTABLE.is_file():
            self.enabled_var.set(self.enabled)
            messagebox.showerror(
                APP_NAME,
                "The UFW firewall program is not available on this system.",
                parent=self.root,
            )
            return

        action = "enable" if desired else "disable"
        target = "on" if desired else "off"
        self.busy = True
        self.status_label.configure(
            text=f"Waiting for administrator approval to turn the firewall {target}…"
        )
        self._sync_controls()
        threading.Thread(
            target=self._change_firewall_in_background,
            args=(pkexec, desired),
            daemon=True,
        ).start()

    def _change_firewall_in_background(self, pkexec: str, desired: bool) -> None:
        action = "enable" if desired else "disable"
        try:
            result = subprocess.run(
                [pkexec, str(UFW_EXECUTABLE), "--force", action],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            if result.returncode != 0:
                if result.returncode == 126:
                    details = "Administrator approval was not granted. The firewall was not changed."
                else:
                    details = result.stderr.strip() or result.stdout.strip()
                    if not details:
                        details = "The firewall command did not complete successfully."
                self.events.put((None, details[-3000:]))
                return

            actual_state, state_error = read_firewall_state()
            if actual_state is not desired:
                self.events.put(
                    (
                        actual_state,
                        state_error or "UFW did not confirm the requested firewall setting.",
                    )
                )
                return
            self.events.put((actual_state, None))
        except subprocess.TimeoutExpired:
            self.events.put((None, "The firewall operation timed out. Refresh the status and try again."))
        except OSError as error:
            self.events.put((None, f"Could not change the firewall setting: {error}"))

    def _drain_events(self) -> None:
        try:
            while True:
                state, error = self.events.get_nowait()
                self.busy = False
                self._refresh_status()
                if error:
                    messagebox.showerror(APP_NAME, error, parent=self.root)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)


def main() -> None:
    root = tk.Tk()
    FirewallSwitch(root)
    root.mainloop()


if __name__ == "__main__":
    main()
