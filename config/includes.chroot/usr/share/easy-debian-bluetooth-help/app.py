#!/usr/bin/env python3
"""A plain-language guide to managing Bluetooth devices with Blueman."""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk


APP_NAME = "Easy Debian Bluetooth Help"


def read_adapter_state() -> tuple[bool | None, str]:
    """Read the default Bluetooth adapter's power state with bluetoothctl."""
    bluetoothctl = shutil.which("bluetoothctl")
    if not bluetoothctl:
        return None, "Bluetooth tools are not installed."

    try:
        result = subprocess.run(
            [bluetoothctl, "show"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        return None, "Checking Bluetooth timed out. Try refreshing the status."
    except OSError as error:
        return None, f"Could not check Bluetooth: {error}"

    output = "\n".join((result.stdout, result.stderr)).strip()
    if "no default controller available" in output.casefold():
        return None, "No Bluetooth adapter is available or detected."
    if result.returncode != 0:
        return None, output[-1200:] or "Bluetooth status could not be checked."

    for line in output.splitlines():
        name, separator, value = line.partition(":")
        if separator and name.strip().casefold() == "powered":
            setting = value.strip().casefold()
            if setting == "yes":
                return True, "Bluetooth is on. Open the manager to find and pair nearby devices."
            if setting == "no":
                return False, "Bluetooth is off. Open the manager to turn the adapter on."

    return None, "Bluetooth adapter status is unavailable. Check the adapter and refresh."


class BluetoothHelp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.busy = False
        self.events: queue.Queue[tuple[bool | None, str]] = queue.Queue()

        self.root.title(APP_NAME)
        self.root.geometry("720x690")
        self.root.minsize(620, 600)
        self._build_ui()
        self._refresh_status()
        self.root.after(100, self._drain_events)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("BluetoothTitle.TLabel", font=("TkDefaultFont", 19, "bold"))
        style.configure("BluetoothStatus.TLabel", font=("TkDefaultFont", 13, "bold"))
        style.configure("BluetoothSection.TLabel", font=("TkDefaultFont", 10, "bold"))

        outer = ttk.Frame(self.root, padding=20)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)

        ttk.Label(outer, text=APP_NAME, style="BluetoothTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Turn Bluetooth on, connect nearby devices, or follow the steps below to fix common pairing problems.",
            wraplength=660,
        ).grid(row=1, column=0, sticky="w", pady=(5, 12))

        status_frame = ttk.LabelFrame(outer, text="Adapter status", padding=(12, 9))
        status_frame.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        status_frame.columnconfigure(0, weight=1)
        self.status_label = ttk.Label(
            status_frame, text="Checking Bluetooth…", style="BluetoothStatus.TLabel"
        )
        self.status_label.grid(row=0, column=0, sticky="w")
        self.status_detail = ttk.Label(
            status_frame,
            text="",
            wraplength=520,
            justify="left",
        )
        self.status_detail.grid(row=1, column=0, sticky="w", pady=(3, 0))
        self.refresh_button = ttk.Button(
            status_frame, text="Refresh", command=self._refresh_status
        )
        self.refresh_button.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))

        instructions = ttk.LabelFrame(outer, text="Connect or remove a device", padding=(14, 10))
        instructions.grid(row=3, column=0, sticky="nsew")
        instructions.columnconfigure(0, weight=1)
        instructions.rowconfigure(1, weight=1)
        ttk.Label(
            instructions,
            text=(
                "Bluetooth Manager handles adapter power, device discovery, pairing, and removal. "
                "Open it to complete these steps:"
            ),
            wraplength=640,
            justify="left",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))
        steps = ttk.Frame(instructions)
        steps.grid(row=1, column=0, sticky="nsew")
        for row in range(4):
            steps.columnconfigure(0, weight=1)
            steps.rowconfigure(row, weight=1)
        for row, text in enumerate(
            (
                "1. Turn on the adapter in Bluetooth Manager.",
                "2. Put your device in pairing mode, then choose Search to find it.",
                "3. Select the device and choose Pair. Confirm any matching code or prompt on both devices; choose Connect if offered.",
                "4. To forget a device, select its paired entry, open its menu, and choose Remove.",
            )
        ):
            ttk.Label(steps, text=text, wraplength=630, justify="left").grid(
                row=row, column=0, sticky="w", pady=4
            )

        troubleshooting = ttk.LabelFrame(
            outer, text="If pairing does not work", padding=(14, 10)
        )
        troubleshooting.grid(row=4, column=0, sticky="ew", pady=(12, 12))
        troubleshooting.columnconfigure(0, weight=1)
        ttk.Label(
            troubleshooting,
            text=(
                "Device not found: make sure it is charged, nearby, and in pairing mode, then search again.\n"
                "Pairing fails: turn Bluetooth off and on, remove the old pairing from both devices, and try again.\n"
                "Bluetooth will not turn on: check airplane mode and any physical wireless switch."
            ),
            wraplength=650,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        controls = ttk.Frame(outer)
        controls.grid(row=5, column=0, sticky="ew")
        controls.columnconfigure(0, weight=1)
        ttk.Label(
            controls,
            text="Device pairing and removal are completed in Bluetooth Manager.",
            wraplength=430,
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.manager_button = ttk.Button(
            controls,
            text="Open Bluetooth Manager",
            command=self._open_manager,
        )
        self.manager_button.grid(row=0, column=1, sticky="e")

    def _refresh_status(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.status_label.configure(text="Checking Bluetooth…")
        self.status_detail.configure(text="")
        self.refresh_button.configure(state="disabled")
        threading.Thread(target=self._read_status_in_background, daemon=True).start()

    def _read_status_in_background(self) -> None:
        self.events.put(read_adapter_state())

    def _drain_events(self) -> None:
        try:
            while True:
                state, detail = self.events.get_nowait()
                self.busy = False
                if state is True:
                    self.status_label.configure(text="Bluetooth is on")
                elif state is False:
                    self.status_label.configure(text="Bluetooth is off")
                elif "No Bluetooth adapter" in detail:
                    self.status_label.configure(text="No Bluetooth adapter detected")
                else:
                    self.status_label.configure(text="Bluetooth status unavailable")
                self.status_detail.configure(text=detail)
                self.refresh_button.configure(state="normal")
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _open_manager(self) -> None:
        manager = shutil.which("blueman-manager")
        if not manager:
            messagebox.showerror(
                APP_NAME,
                "Bluetooth Manager is not available. Check that Blueman is installed.",
                parent=self.root,
            )
            return
        try:
            subprocess.Popen(
                [manager],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            messagebox.showerror(
                APP_NAME,
                f"Could not open Bluetooth Manager: {error}",
                parent=self.root,
            )


def main() -> None:
    root = tk.Tk()
    BluetoothHelp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
