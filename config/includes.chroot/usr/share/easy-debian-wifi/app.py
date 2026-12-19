#!/usr/bin/env python3
"""Plain-language Wi-Fi setup and troubleshooting guide for Easy Debian."""

from __future__ import annotations

import shutil
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk


APP_NAME = "Easy Debian Wi-Fi Help"
GUIDES = (
    (
        "Connect",
        "Join a wireless network",
        (
            (
                "Open the network menu",
                "Click the network or Wi-Fi icon near the clock on the desktop panel.",
            ),
            (
                "Choose your network",
                "Select your Wi-Fi network name from the list, then choose Connect if asked.",
            ),
            (
                "Enter the password",
                "Type the network password carefully. It is case-sensitive. Then choose Connect.",
            ),
            (
                "Check the connection",
                "Wait for the icon to show that you are connected, then open a website in Firefox.",
            ),
        ),
    ),
    (
        "Network missing",
        "If your network is not in the list",
        (
            (
                "Make sure Wi-Fi is on",
                "Open the network menu. If Enable Wi-Fi is shown, select it. Also check that airplane mode is off and any hardware Wi-Fi switch is on.",
            ),
            (
                "Refresh the list",
                "Close and reopen the menu. You can also turn Wi-Fi off and back on from the menu, then wait a few seconds.",
            ),
            (
                "Check the signal and router",
                "Move closer to the router and make sure it is powered on. Check whether another phone or computer can see the network.",
            ),
            (
                "For a hidden network",
                "Choose Connect to Hidden Wi-Fi Network in the network menu, if available, and enter the exact network name and password.",
            ),
            (
                "If Wi-Fi is still unavailable",
                "Restart the computer. If there is still no Wi-Fi option, the wireless adapter may be switched off or unsupported; ask the computer's support contact for help.",
            ),
        ),
    ),
    (
        "Forgot password",
        "If you do not know the network password",
        (
            (
                "Ask the network owner",
                "Check the router label or setup paperwork, or ask the person who manages the network. The Wi-Fi password is different from your computer sign-in password.",
            ),
            (
                "If the password was changed",
                "Choose the network in the menu and enter the current password when prompted. Check with the network owner if you are unsure which password is current.",
            ),
            (
                "Remove an outdated saved connection",
                "If the computer keeps trying an old password, open saved Wi-Fi connections below. "
                "Select and remove the old Wi-Fi profile, then choose the network from the menu "
                "and enter the current password.",
            ),
        ),
    ),
    (
        "Reconnect",
        "If a connection drops",
        (
            (
                "Reconnect from the menu",
                "Open the network menu, make sure Wi-Fi is enabled, and select your network again. Enter the current password if asked.",
            ),
            (
                "Check the signal",
                "Move closer to the router. If Wi-Fi is connected but websites do not load, check whether another device can access the internet.",
            ),
            (
                "Refresh Wi-Fi",
                "Turn Wi-Fi off from the network menu, wait a few seconds, and turn it back on. Then select your network again.",
            ),
            (
                "Find out where the problem is",
                "If other devices are offline too, the router or internet service may be having a problem. If only this computer disconnects repeatedly, restart it or ask your network administrator for help.",
            ),
        ),
    ),
)


class WifiGuide:
    BACKGROUND = "#f3f6fb"
    SURFACE = "#ffffff"
    HERO = "#12345a"
    ACCENT = "#2878d0"
    TEXT = "#1d2939"
    MUTED = "#596579"
    BORDER = "#dfe7f1"
    PALE_BLUE = "#e8f1ff"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("900x750")
        self.root.minsize(720, 650)
        self.root.configure(background=self.BACKGROUND)

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Guide.TFrame", background=self.BACKGROUND)
        style.configure("Hero.TFrame", background=self.HERO)
        style.configure(
            "HeroEyebrow.TLabel",
            background=self.HERO,
            foreground="#b8d6f7",
            font=("TkDefaultFont", 9, "bold"),
        )
        style.configure(
            "HeroTitle.TLabel",
            background=self.HERO,
            foreground="#ffffff",
            font=("TkDefaultFont", 21, "bold"),
        )
        style.configure(
            "HeroSubtitle.TLabel",
            background=self.HERO,
            foreground="#d7e6f8",
            font=("TkDefaultFont", 10),
        )
        style.configure(
            "PageTitle.TLabel",
            background=self.BACKGROUND,
            foreground=self.TEXT,
            font=("TkDefaultFont", 14, "bold"),
        )
        style.configure(
            "Guide.TNotebook",
            background=self.BACKGROUND,
            borderwidth=0,
            tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "Guide.TNotebook.Tab",
            background=self.BACKGROUND,
            foreground=self.MUTED,
            padding=(13, 9),
            font=("TkDefaultFont", 10, "bold"),
            borderwidth=0,
        )
        style.map(
            "Guide.TNotebook.Tab",
            background=[("selected", self.SURFACE)],
            foreground=[("selected", self.ACCENT)],
        )
        style.configure(
            "Accent.TButton",
            background=self.ACCENT,
            foreground="#ffffff",
            bordercolor=self.ACCENT,
            padding=(13, 8),
            font=("TkDefaultFont", 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#1f66b5"), ("pressed", "#1b5799")],
            foreground=[("disabled", "#d8e2ef")],
        )
        style.configure(
            "Quiet.TButton",
            background=self.BACKGROUND,
            foreground=self.TEXT,
            padding=(13, 8),
        )
        style.map("Quiet.TButton", background=[("active", "#e7edf5")])

        outer = ttk.Frame(root, style="Guide.TFrame", padding=24)
        outer.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)
        outer.columnconfigure(0, weight=1)

        self._build_header(outer)
        self.notebook = ttk.Notebook(outer, style="Guide.TNotebook")
        self.notebook.grid(row=1, column=0, sticky="nsew", pady=(18, 10))
        for tab_title, page_title, steps in GUIDES:
            self._add_guide_page(tab_title, page_title, steps)

        ttk.Separator(outer, orient="horizontal").grid(
            row=2, column=0, sticky="ew", pady=(2, 10)
        )
        footer = ttk.Frame(outer, style="Guide.TFrame")
        footer.grid(row=3, column=0, sticky="ew")
        ttk.Button(
            footer,
            text="Open saved Wi-Fi connections",
            command=self.open_connection_editor,
            style="Accent.TButton",
        ).pack(side="left")
        ttk.Button(
            footer,
            text="Close",
            command=self.root.destroy,
            style="Quiet.TButton",
        ).pack(side="right")

    def _build_header(self, parent: ttk.Frame) -> None:
        header = ttk.Frame(parent, style="Hero.TFrame", padding=(20, 18))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)

        icon = tk.Canvas(
            header,
            width=58,
            height=58,
            background=self.HERO,
            highlightthickness=0,
        )
        icon.grid(row=0, column=0, rowspan=3, padx=(0, 16))
        icon.create_oval(2, 2, 56, 56, fill="#254d76", outline="")
        for inset in (12, 20, 28):
            icon.create_arc(
                inset,
                inset,
                58 - inset,
                58 - inset,
                start=45,
                extent=90,
                style="arc",
                outline="#ffffff",
                width=3,
            )
        icon.create_oval(26, 40, 32, 46, fill="#ffffff", outline="")

        ttk.Label(
            header, text="EASY DEBIAN · CONNECTIVITY", style="HeroEyebrow.TLabel"
        ).grid(row=0, column=1, sticky="w")
        ttk.Label(header, text="Wi-Fi Help", style="HeroTitle.TLabel").grid(
            row=1, column=1, sticky="w", pady=(1, 0)
        )
        ttk.Label(
            header,
            text="Simple steps to connect and get back online.",
            style="HeroSubtitle.TLabel",
        ).grid(row=2, column=1, sticky="w", pady=(2, 0))

    def _add_guide_page(
        self,
        tab_title: str,
        page_title: str,
        steps: tuple[tuple[str, str], ...],
    ) -> None:
        page = tk.Frame(
            self.notebook,
            background=self.BACKGROUND,
            padx=12,
            pady=14,
        )
        ttk.Label(page, text=page_title, style="PageTitle.TLabel").pack(
            anchor="w", pady=(0, 12)
        )

        for number, (title, description) in enumerate(steps, start=1):
            card = tk.Frame(
                page,
                background=self.SURFACE,
                highlightbackground=self.BORDER,
                highlightcolor=self.BORDER,
                highlightthickness=1,
                bd=0,
                padx=14,
                pady=10,
            )
            card.pack(fill="x", pady=(0, 8))
            badge = tk.Label(
                card,
                text=f"{number:02}",
                background=self.PALE_BLUE,
                foreground=self.ACCENT,
                font=("TkDefaultFont", 10, "bold"),
                padx=8,
                pady=5,
            )
            badge.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 13))
            card.columnconfigure(1, weight=1)
            tk.Label(
                card,
                text=title,
                background=self.SURFACE,
                foreground=self.TEXT,
                font=("TkDefaultFont", 10, "bold"),
                anchor="w",
            ).grid(row=0, column=1, sticky="ew")
            tk.Label(
                card,
                text=description,
                background=self.SURFACE,
                foreground=self.MUTED,
                font=("TkDefaultFont", 10),
                justify="left",
                anchor="w",
                wraplength=650,
            ).grid(row=1, column=1, sticky="ew", pady=(3, 0))

        self.notebook.add(page, text=tab_title)

    def open_connection_editor(self) -> None:
        editor = shutil.which("nm-connection-editor")
        if not editor:
            messagebox.showerror(
                APP_NAME,
                "Saved network settings are not available on this system. "
                "You can still choose a network from the desktop network menu.",
                parent=self.root,
            )
            return
        try:
            subprocess.Popen(
                [editor],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            messagebox.showerror(
                APP_NAME,
                f"Could not open saved Wi-Fi connections: {error}",
                parent=self.root,
            )


def main() -> None:
    root = tk.Tk()
    WifiGuide(root)
    root.mainloop()


if __name__ == "__main__":
    main()
