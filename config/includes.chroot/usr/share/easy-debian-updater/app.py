#!/usr/bin/env python3
"""A graphical Debian package updater for Easy Debian."""

from __future__ import annotations

import queue
import re
import shutil
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Any, Callable


APP_NAME = "Easy Debian System Updater"
UPGRADABLE_LINE = re.compile(
    r"^(?P<package>[^/\s]+)/\S+\s+(?P<available>\S+).*?"
    r"\[upgradable from:\s*(?P<current>[^\]]+)\]"
)


class SystemUpdater:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.updates: list[tuple[str, str, str]] = []
        self.busy = False
        self.events: queue.Queue[tuple[str, Any, str | None]] = queue.Queue()

        self.root.title(APP_NAME)
        self.root.geometry("850x590")
        self.root.minsize(700, 460)
        self._build_ui()
        self._sync_controls()
        self.root.after(100, self._drain_events)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("UpdaterTitle.TLabel", font=("TkDefaultFont", 19, "bold"))

        outer = ttk.Frame(self.root, padding=20)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="UpdaterTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text=(
                "Check Debian for system and application updates. Review the packages "
                "before installing them."
            ),
            wraplength=790,
        ).grid(row=1, column=0, sticky="w", pady=(5, 14))

        list_frame = ttk.LabelFrame(outer, text="Available updates", padding=10)
        list_frame.grid(row=2, column=0, sticky="nsew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)

        self.updates_tree = ttk.Treeview(
            list_frame,
            columns=("package", "current", "available"),
            show="headings",
            selectmode="browse",
        )
        self.updates_tree.heading("package", text="Package")
        self.updates_tree.heading("current", text="Installed version")
        self.updates_tree.heading("available", text="Available version")
        self.updates_tree.column("package", width=300, minwidth=150, stretch=True)
        self.updates_tree.column("current", width=190, minwidth=120, stretch=True)
        self.updates_tree.column("available", width=190, minwidth=120, stretch=True)
        self.updates_tree.grid(row=0, column=0, sticky="nsew")

        self.vertical_scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.updates_tree.yview
        )
        self.vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        self.horizontal_scrollbar = ttk.Scrollbar(
            list_frame, orient="horizontal", command=self.updates_tree.xview
        )
        self.horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        self.updates_tree.configure(
            yscrollcommand=self.vertical_scrollbar.set,
            xscrollcommand=self.horizontal_scrollbar.set,
        )

        self.empty_label = ttk.Label(
            list_frame,
            text="Select Check for updates to see which packages can be upgraded.",
            justify="center",
            wraplength=600,
        )
        self.empty_label.grid(row=0, column=0, sticky="nsew")
        self.updates_tree.grid_remove()
        vertical.grid_remove()
        horizontal.grid_remove()

        self.status_label = ttk.Label(
            outer,
            text="Ready to check for updates.",
            anchor="w",
            wraplength=790,
        )
        self.status_label.grid(row=3, column=0, sticky="ew", pady=(12, 4))
        self.progress = ttk.Progressbar(outer, mode="indeterminate", length=260)
        self.progress.grid(row=4, column=0, sticky="ew")
        self.progress.grid_remove()

        controls = ttk.Frame(outer)
        controls.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        self.checked_label = ttk.Label(controls, text="Not checked yet")
        self.checked_label.pack(side="left", anchor="w")
        self.install_button = ttk.Button(
            controls, text="Install updates", command=self._install_updates
        )
        self.install_button.pack(side="right", padx=(8, 0))
        self.check_button = ttk.Button(
            controls, text="Check for updates", command=self._check_updates
        )
        self.check_button.pack(side="right")

    def _sync_controls(self) -> None:
        self.check_button.configure(state="disabled" if self.busy else "normal")
        self.install_button.configure(
            state="normal" if self.updates and not self.busy else "disabled",
            text=f"Install {len(self.updates)} updates" if self.updates else "Install updates",
        )

    def _show_updates(self, status: str | None = None) -> None:
        for item in self.updates_tree.get_children():
            self.updates_tree.delete(item)
        for package, current, available in self.updates:
            self.updates_tree.insert("", "end", values=(package, current, available))

        if self.updates:
            self.empty_label.grid_remove()
            self.updates_tree.grid()
            self.vertical_scrollbar.grid()
            self.horizontal_scrollbar.grid()
            default_status = f"{len(self.updates)} package update(s) are available."
        else:
            self.updates_tree.grid_remove()
            self.vertical_scrollbar.grid_remove()
            self.horizontal_scrollbar.grid_remove()
            self.empty_label.configure(text="Your system is up to date.")
            self.empty_label.grid()
            default_status = "No package updates are available."
        self.status_label.configure(text=status or default_status)
        self._sync_controls()

    def _start_task(self, name: str, message: str, operation: Callable[[], Any]) -> None:
        if self.busy:
            return
        self.busy = True
        self.status_label.configure(text=message)
        self.progress.grid()
        self.progress.start(12)
        self._sync_controls()

        def run() -> None:
            try:
                self.events.put((name, operation(), None))
            except Exception as error:
                self.events.put((name, None, str(error)))

        threading.Thread(target=run, daemon=True).start()

    def _check_updates(self) -> None:
        self.updates = []
        self._show_updates()
        self.checked_label.configure(text="Checking now…")
        self._start_task(
            "check",
            "Refreshing Debian package information and checking for updates…",
            self._refresh_and_list,
        )

    def _install_updates(self) -> None:
        if not self.updates or self.busy:
            return
        if not messagebox.askyesno(
            "Install system updates?",
            f"Install all {len(self.updates)} available package update(s)?",
            parent=self.root,
        ):
            return
        self._start_task(
            "install",
            "Installing updates. This may take several minutes; please keep the computer on.",
            self._install_and_list,
        )

    @staticmethod
    def _run_privileged_apt(arguments: list[str], timeout: int) -> str:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            raise RuntimeError("The desktop authorization service is not available.")
        command = [
            pkexec,
            "/usr/bin/env",
            "DEBIAN_FRONTEND=noninteractive",
            "/usr/bin/apt-get",
            *arguments,
        ]
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("The package operation timed out. Check your connection and try again.") from error
        if result.returncode != 0:
            details = result.stderr.strip() or result.stdout.strip()
            if not details:
                details = "The operation was cancelled or could not be authorized."
            raise RuntimeError(details[-4000:])
        return result.stdout

    @staticmethod
    def _list_upgradable() -> list[tuple[str, str, str]]:
        try:
            result = subprocess.run(
                ["apt", "list", "--upgradable"],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("Reading the available updates timed out.") from error
        if result.returncode != 0:
            details = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(details or "Could not read the available updates.")

        updates: list[tuple[str, str, str]] = []
        for line in result.stdout.splitlines():
            match = UPGRADABLE_LINE.match(line.strip())
            if match:
                updates.append(
                    (
                        match.group("package"),
                        match.group("current"),
                        match.group("available"),
                    )
                )
        return sorted(updates, key=lambda update: update[0].casefold())

    def _refresh_and_list(self) -> list[tuple[str, str, str]]:
        self._run_privileged_apt(["update"], timeout=900)
        return self._list_upgradable()

    def _install_and_list(self) -> list[tuple[str, str, str]]:
        self._run_privileged_apt(
            ["upgrade", "--with-new-pkgs", "--yes"],
            timeout=1800,
        )
        return self._list_upgradable()

    def _drain_events(self) -> None:
        try:
            while True:
                name, result, error = self.events.get_nowait()
                self.busy = False
                self.progress.stop()
                self.progress.grid_remove()
                if error:
                    self.status_label.configure(text="The update operation could not be completed.")
                    if name == "install":
                        self.checked_label.configure(
                            text="Installation failed; try again when ready."
                        )
                    else:
                        self.checked_label.configure(text="Check failed; try again when ready.")
                    messagebox.showerror(APP_NAME, error, parent=self.root)
                else:
                    self.updates = result
                    self.checked_label.configure(
                        text=f"Last checked at {datetime.now().strftime('%H:%M')}"
                    )
                    status = None
                    if name == "install":
                        if self.updates:
                            status = (
                                f"Installation finished. {len(self.updates)} update(s) remain available."
                            )
                        else:
                            status = "Updates installed successfully. Your system is up to date."
                    self._show_updates(status=status)
                self._sync_controls()
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)


def main() -> None:
    root = tk.Tk()
    SystemUpdater(root)
    root.mainloop()


if __name__ == "__main__":
    main()
