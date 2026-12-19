#!/usr/bin/env python3
"""First-run getting-started guide for Easy Debian."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable


APP_NAME = "Welcome to Easy Debian"
ANTIVIRUS_APP = Path("/usr/share/easy-debian-antivirus/app.py")
UPDATER_APP = Path("/usr/share/easy-debian-updater/app.py")
WIFI_GUIDE_APP = Path("/usr/share/easy-debian-wifi/app.py")
SCREENSHOT_APP = Path("/usr/share/easy-debian-screenshot/app.py")
DISK_ANALYZER_APP = Path("/usr/share/easy-debian-disk-analyzer/app.py")


def welcome_marker() -> Path:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return config_home / "easy-debian" / "welcome-seen"


class WelcomeGuide:
    def __init__(self, root: tk.Tk, first_run: bool) -> None:
        self.root = root
        self.first_run = first_run
        self.marker = welcome_marker()

        self.root.title(APP_NAME)
        self.root.geometry("860x720")
        self.root.minsize(700, 580)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._build_ui()

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("WelcomeTitle.TLabel", font=("TkDefaultFont", 21, "bold"))
        style.configure("WelcomeSubtitle.TLabel", font=("TkDefaultFont", 11))

        outer = ttk.Frame(self.root, padding=22)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="WelcomeTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Your desktop is ready. Here are a few simple ways to get started.",
            style="WelcomeSubtitle.TLabel",
            wraplength=780,
        ).grid(row=1, column=0, sticky="w", pady=(5, 15))

        cards = ttk.Frame(outer)
        cards.grid(row=2, column=0, sticky="nsew")
        cards.columnconfigure(0, weight=1)
        cards.columnconfigure(1, weight=1)
        for row in range(3):
            cards.rowconfigure(row, weight=1)

        self._add_card(
            cards,
            row=0,
            column=0,
            title="Getting around the desktop",
            description=(
                "Easy Debian uses XFCE. Use Applications on the bottom panel to find apps "
                "and its system controls for network and sound. The numbered workspace "
                "switcher shows the active workspace; click another to switch or drag a "
                "window onto it to move the window. Use Workspace Settings to add or rename "
                "workspaces. Snap windows by dragging their title bar to a screen edge or "
                "pressing Windows/Super+Left/Right; use the title-bar maximize button or "
                "Alt+F10 to maximize or restore."
            ),
            button_text="Workspace settings",
            command=self.open_workspace_settings,
        )
        self._add_card(
            cards,
            row=0,
            column=1,
            title="Browse the web",
            description="Firefox ESR is your web browser. Open it to visit websites and use online services.",
            button_text="Open Firefox",
            command=self.open_browser,
        )
        self._add_card(
            cards,
            row=1,
            column=0,
            title="Change appearance",
            description=(
                "Choose a theme, icons, fonts, and other visual options in Appearance. "
                "For more desktop and device controls, open Settings Manager from the Applications menu."
            ),
            button_text="Open Appearance settings",
            command=self.open_appearance,
        )
        self._add_card(
            cards,
            row=1,
            column=1,
            title="Install or remove apps",
            description=(
                "Synaptic is the software manager. Search for a program, mark it to install "
                "or remove, then choose Apply to make the changes."
            ),
            button_text="Open software manager",
            command=self.open_software_manager,
        )
        self._add_card(
            cards,
            row=2,
            column=0,
            title="Get software updates",
            description=(
                "Automatic security updates are installed daily while online and do not "
                "restart your computer. Use the system updater to check for all available "
                "updates, review package versions, and install them with administrator approval."
            ),
            button_text="Open system updater",
            command=self.open_updater,
        )
        self._add_card(
            cards,
            row=2,
            column=1,
            title="Scan for viruses",
            description=(
                "Easy Debian Antivirus uses ClamAV. Update virus definitions, scan a file "
                "or folder, then quarantine detections or delete them permanently."
            ),
            button_text="Open antivirus",
            command=self.open_antivirus,
        )

        footer = ttk.Frame(outer)
        footer.grid(row=3, column=0, sticky="ew", pady=(14, 0))
        ttk.Label(
            footer,
            text="You can reopen this guide later from the Applications menu.",
        ).pack(side="left", anchor="w")
        ttk.Button(footer, text="Done", command=self.close).pack(side="right")
        ttk.Button(
            footer, text="Disk space", command=self.open_disk_analyzer
        ).pack(side="right", padx=(0, 8))
        ttk.Button(
            footer, text="Screenshot tool", command=self.open_screenshot_tool
        ).pack(side="right", padx=(0, 8))
        ttk.Button(
            footer, text="Wi-Fi help", command=self.open_wifi_guide
        ).pack(side="right", padx=(0, 8))

    def _add_card(
        self,
        parent: ttk.Frame,
        *,
        row: int,
        column: int,
        title: str,
        description: str,
        button_text: str | None = None,
        command: Callable[[], None] | None = None,
    ) -> None:
        card = ttk.LabelFrame(parent, text=title, padding=(13, 10))
        card.grid(row=row, column=column, sticky="nsew", padx=5, pady=5)
        card.columnconfigure(0, weight=1)
        card.rowconfigure(0, weight=1)
        ttk.Label(
            card,
            text=description,
            justify="left",
            wraplength=345,
        ).grid(row=0, column=0, sticky="nw")
        if button_text and command:
            ttk.Button(card, text=button_text, command=command).grid(
                row=1, column=0, sticky="e", pady=(12, 0)
            )

    def _launch(self, display_name: str, command: list[str] | None) -> None:
        if not command:
            messagebox.showerror(
                APP_NAME,
                f"{display_name} is not available on this system.",
                parent=self.root,
            )
            return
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
                f"Could not open {display_name}: {error}",
                parent=self.root,
            )

    def open_browser(self) -> None:
        browser = shutil.which("firefox-esr") or shutil.which("firefox")
        self._launch("Firefox", [browser] if browser else None)

    def open_appearance(self) -> None:
        settings = shutil.which("xfce4-appearance-settings")
        self._launch("Appearance settings", [settings] if settings else None)

    def open_workspace_settings(self) -> None:
        settings = shutil.which("xfce4-workspace-settings")
        self._launch("Workspace settings", [settings] if settings else None)

    def open_software_manager(self) -> None:
        helper = shutil.which("synaptic-pkexec")
        if helper:
            self._launch("Synaptic", [helper])
            return

        pkexec = shutil.which("pkexec")
        if pkexec and Path("/usr/sbin/synaptic").is_file():
            self._launch("Synaptic", [pkexec, "/usr/sbin/synaptic"])
            return
        self._launch("Synaptic", None)

    def open_updater(self) -> None:
        python = shutil.which("python3") or sys.executable
        if not UPDATER_APP.is_file():
            self._launch("Easy Debian System Updater", None)
            return
        self._launch("Easy Debian System Updater", [python, str(UPDATER_APP)])

    def open_wifi_guide(self) -> None:
        python = shutil.which("python3") or sys.executable
        if not WIFI_GUIDE_APP.is_file():
            self._launch("Easy Debian Wi-Fi Help", None)
            return
        self._launch("Easy Debian Wi-Fi Help", [python, str(WIFI_GUIDE_APP)])

    def open_antivirus(self) -> None:
        python = shutil.which("python3") or sys.executable
        if not ANTIVIRUS_APP.is_file():
            self._launch("Easy Debian Antivirus", None)
            return
        self._launch("Easy Debian Antivirus", [python, str(ANTIVIRUS_APP)])

    def open_screenshot_tool(self) -> None:
        python = shutil.which("python3") or sys.executable
        if not SCREENSHOT_APP.is_file():
            self._launch("Screenshot and Snipping Tool", None)
            return
        self._launch("Screenshot and Snipping Tool", [python, str(SCREENSHOT_APP)])

    def open_disk_analyzer(self) -> None:
        python = shutil.which("python3") or sys.executable
        if not DISK_ANALYZER_APP.is_file():
            self._launch("Easy Debian Disk Space Analyzer", None)
            return
        self._launch("Easy Debian Disk Space Analyzer", [python, str(DISK_ANALYZER_APP)])

    def close(self) -> None:
        if self.first_run:
            try:
                self.marker.parent.mkdir(parents=True, exist_ok=True)
                self.marker.write_text("completed\n", encoding="utf-8")
            except OSError:
                pass
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument(
        "--first-run",
        action="store_true",
        help="only show automatically until the guide has been completed once",
    )
    args = parser.parse_args()

    marker = welcome_marker()
    if args.first_run and marker.exists():
        return

    root = tk.Tk()
    WelcomeGuide(root, first_run=args.first_run)
    root.mainloop()


if __name__ == "__main__":
    main()
