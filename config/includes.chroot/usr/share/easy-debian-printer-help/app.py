#!/usr/bin/env python3
"""Graphical printer setup guidance for Easy Debian."""

from __future__ import annotations

import shutil
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk


APP_NAME = "Easy Debian Printer Setup"
TEST_PAGE = "/usr/share/cups/data/testprint"


class PrinterHelp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("900x700")
        self.root.minsize(700, 580)

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("PrinterTitle.TLabel", font=("TkDefaultFont", 19, "bold"))
        style.configure("PrinterSection.TLabel", font=("TkDefaultFont", 10, "bold"))

        outer = ttk.Frame(root, padding=22)
        outer.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        ttk.Label(outer, text=APP_NAME, style="PrinterTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Connect a printer, choose a compatible driver, and print a test page.",
            wraplength=820,
        ).grid(row=1, column=0, sticky="w", pady=(5, 14))

        setup_frame = ttk.LabelFrame(outer, text="Find and set up a printer", padding=14)
        setup_frame.grid(row=2, column=0, sticky="nsew", pady=(0, 12))
        setup_frame.columnconfigure(0, weight=1)
        ttk.Label(
            setup_frame,
            text=(
                "Connect the printer by USB, or connect the printer and computer to the same "
                "network. Open Printer Setup and choose Add Printer to find nearby USB and "
                "network printers. Select your printer model and the suggested driver, then "
                "follow the setup prompts."
            ),
            wraplength=790,
            justify="left",
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(
            setup_frame,
            text="Open Printer Setup",
            command=self.open_printer_setup,
        ).grid(row=1, column=0, sticky="e", pady=(12, 0))

        driver_frame = ttk.LabelFrame(outer, text="If no compatible driver is listed", padding=14)
        driver_frame.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        driver_frame.columnconfigure(0, weight=1)
        ttk.Label(
            driver_frame,
            text=(
                "Check the printer's exact make and model. If it supports driverless printing, "
                "try the IPP Everywhere or driverless option. Otherwise, use the software "
                "manager to find and install a Debian driver package for that model, then try "
                "Printer Setup again. If Debian has no matching driver and the printer has no "
                "driverless support, it is not supported by the available drivers."
            ),
            wraplength=790,
            justify="left",
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(
            driver_frame,
            text="Open software manager",
            command=self.open_software_manager,
        ).grid(row=1, column=0, sticky="e", pady=(12, 0))

        test_frame = ttk.LabelFrame(outer, text="Print a test page", padding=14)
        test_frame.grid(row=4, column=0, sticky="ew")
        test_frame.columnconfigure(1, weight=1)
        ttk.Label(test_frame, text="Configured printer:").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        self.printer_var = tk.StringVar()
        self.printer_selector = ttk.Combobox(
            test_frame,
            textvariable=self.printer_var,
            state="disabled",
            width=36,
        )
        self.printer_selector.grid(row=0, column=1, sticky="ew")
        self.refresh_button = ttk.Button(
            test_frame, text="Refresh", command=self.refresh_printers
        )
        self.refresh_button.grid(row=0, column=2, padx=(8, 0))
        self.test_button = ttk.Button(
            test_frame, text="Print test page", command=self.print_test_page, state="disabled"
        )
        self.test_button.grid(row=1, column=2, sticky="e", pady=(10, 0))
        self.status_label = ttk.Label(
            test_frame,
            text="Checking configured printers…",
            wraplength=650,
            justify="left",
        )
        self.status_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.printer_selector.bind("<<ComboboxSelected>>", self._selection_changed)
        self.refresh_printers()

    def open_printer_setup(self) -> None:
        command = shutil.which("system-config-printer")
        if not command:
            messagebox.showerror(
                APP_NAME,
                "Printer Setup is not installed. Install system-config-printer from the software manager.",
                parent=self.root,
            )
            return
        try:
            subprocess.Popen(
                [command],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            messagebox.showerror(APP_NAME, f"Could not open Printer Setup: {error}", parent=self.root)

    def open_software_manager(self) -> None:
        command = shutil.which("synaptic-pkexec")
        if command:
            self._launch_software_manager([command])
            return
        pkexec = shutil.which("pkexec")
        if pkexec and shutil.which("synaptic"):
            self._launch_software_manager([pkexec, "/usr/sbin/synaptic"])
            return
        messagebox.showerror(
            APP_NAME,
            "The graphical software manager is not available. Install a matching printer driver from Debian's repositories.",
            parent=self.root,
        )

    def _launch_software_manager(self, command: list[str]) -> None:
        try:
            subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            messagebox.showerror(
                APP_NAME,
                f"Could not open the software manager: {error}",
                parent=self.root,
            )

    def refresh_printers(self) -> None:
        lpstat = shutil.which("lpstat")
        if not lpstat:
            self._set_printers([], "CUPS printer tools are not available.")
            return
        try:
            result = subprocess.run(
                [lpstat, "-p"],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
        except (OSError, subprocess.TimeoutExpired):
            self._set_printers([], "Could not check configured printers.")
            return
        if result.returncode != 0:
            details = result.stderr.strip() or result.stdout.strip()
            message = "Could not contact the printer service. Check that CUPS is running."
            if details:
                message = f"{message} {details[:350]}"
            self._set_printers([], message)
            return

        printers = []
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[0] == "printer" and fields[1] not in printers:
                printers.append(fields[1])
        if printers:
            self._set_printers(printers, f"Found {len(printers)} configured printer(s).")
        else:
            self._set_printers(
                [],
                "No printer is set up yet. Choose Open Printer Setup to add a USB or network printer.",
            )

    def _set_printers(self, printers: list[str], message: str) -> None:
        self.printer_selector.configure(values=printers, state="readonly" if printers else "disabled")
        self.printer_var.set(printers[0] if printers else "")
        self.test_button.configure(state="normal" if printers else "disabled")
        self.status_label.configure(text=message)

    def _selection_changed(self, _event: tk.Event) -> None:
        self.test_button.configure(
            state="normal" if self.printer_var.get().strip() else "disabled"
        )

    def print_test_page(self) -> None:
        printer = self.printer_var.get().strip()
        if not printer:
            return
        lp = shutil.which("lp")
        if not lp:
            messagebox.showerror(
                APP_NAME,
                "CUPS printing tools are not available.",
                parent=self.root,
            )
            return
        try:
            result = subprocess.run(
                [lp, "-d", printer, TEST_PAGE],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=20,
            )
        except subprocess.TimeoutExpired:
            self.status_label.configure(text="The print request took too long to respond.")
            return
        except OSError as error:
            messagebox.showerror(APP_NAME, f"Could not send the test page: {error}", parent=self.root)
            return

        if result.returncode != 0:
            details = result.stderr.strip() or result.stdout.strip()
            messagebox.showerror(
                APP_NAME,
                "Could not print the test page. Check the printer connection and driver.\n\n"
                + (details[:1800] or "CUPS did not accept the print request."),
                parent=self.root,
            )
            return
        self.status_label.configure(
            text=f"Test page sent to {printer}. Check the printer's output."
        )


def main() -> None:
    root = tk.Tk()
    PrinterHelp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
