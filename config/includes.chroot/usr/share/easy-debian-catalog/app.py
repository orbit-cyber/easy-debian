#!/usr/bin/env python3
"""A small curated application catalog for Easy Debian."""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any


APP_NAME = "Easy Debian App Catalog"
CATEGORIES = ("All categories", "Internet", "Office", "Graphics", "Utilities")

APPLICATIONS = (
    (
        "Thunderbird",
        "thunderbird",
        "Read and organize email from your email accounts.",
        "Internet",
    ),
    (
        "LibreOffice Writer",
        "libreoffice-writer",
        "Create and edit letters, homework, and other documents.",
        "Office",
    ),
    (
        "GIMP Image Editor",
        "gimp",
        "Edit photographs and create or adjust images.",
        "Graphics",
    ),
    (
        "VLC Media Player",
        "vlc",
        "Play most video and audio files in one familiar player.",
        "Utilities",
    ),
    (
        "Audacity",
        "audacity",
        "Record, trim, and edit audio.",
        "Utilities",
    ),
    (
        "KeePassXC",
        "keepassxc",
        "Store passwords in an encrypted password vault.",
        "Utilities",
    ),
)

LAUNCH_COMMANDS = {
    "thunderbird": ("thunderbird",),
    "libreoffice-writer": ("libreoffice", "--writer"),
    "gimp": ("gimp",),
    "vlc": ("vlc",),
    "audacity": ("audacity",),
    "keepassxc": ("keepassxc",),
}


class ApplicationCatalog:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue[tuple[str, str | None]] = queue.Queue()
        self.busy = False
        self.installed: set[str] = set()
        self.buttons: dict[str, ttk.Button] = {}
        self.statuses: dict[str, ttk.Label] = {}
        self.search_var = tk.StringVar()
        self.category_var = tk.StringVar(value=CATEGORIES[0])

        self.root.title(APP_NAME)
        self.root.geometry("900x700")
        self.root.minsize(720, 580)
        self._build_ui()
        self._refresh_installed()
        self.root.after(100, self._drain_events)
        self.root.after(15000, self._periodic_refresh)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("CatalogTitle.TLabel", font=("TkDefaultFont", 19, "bold"))
        style.configure("AppName.TLabel", font=("TkDefaultFont", 12, "bold"))
        style.configure("Category.TLabel", font=("TkDefaultFont", 9, "bold"))

        outer = ttk.Frame(self.root, padding=20)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="CatalogTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text=(
                "Useful programs you can add from Debian's software repositories. "
                "Choose Install to download an application."
            ),
            wraplength=820,
        ).grid(row=1, column=0, sticky="w", pady=(5, 12))

        filters = ttk.Frame(outer)
        filters.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        filters.columnconfigure(1, weight=1)
        ttk.Label(filters, text="Search apps:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        search_entry = ttk.Entry(filters, textvariable=self.search_var)
        search_entry.grid(row=0, column=1, sticky="ew", padx=(0, 16))
        ttk.Label(filters, text="Category:").grid(row=0, column=2, sticky="w", padx=(0, 8))
        self.category_selector = ttk.Combobox(
            filters,
            textvariable=self.category_var,
            values=CATEGORIES,
            state="readonly",
            width=18,
        )
        self.category_selector.grid(row=0, column=3, sticky="e")
        self.refresh_button = ttk.Button(
            filters, text="Refresh status", command=self._refresh_installed
        )
        self.refresh_button.grid(row=0, column=4, sticky="e", padx=(10, 0))
        self.category_selector.bind("<<ComboboxSelected>>", self._render_applications)
        self.search_var.trace_add("write", self._render_applications)

        self.catalog_grid = ttk.Frame(outer)
        self.catalog_grid.grid(row=3, column=0, sticky="nsew")
        self.catalog_grid.columnconfigure(0, weight=1)
        self.catalog_grid.columnconfigure(1, weight=1)

        self.status_label = ttk.Label(
            outer,
            text="Connect to the internet to install applications.",
            anchor="w",
            wraplength=820,
        )
        self.status_label.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(
            outer,
            text="Installing requires an internet connection and desktop authorization.",
        ).grid(row=5, column=0, sticky="w", pady=(5, 0))
        self._render_applications()

    def _render_applications(self, *_event: Any) -> None:
        for child in self.catalog_grid.winfo_children():
            child.destroy()
        self.buttons.clear()
        self.statuses.clear()

        query = self.search_var.get().strip().casefold()
        selected_category = self.category_var.get()
        matching = [
            application
            for application in APPLICATIONS
            if (selected_category == CATEGORIES[0] or application[3] == selected_category)
            and (
                not query
                or query in application[0].casefold()
                or query in application[2].casefold()
            )
        ]

        if not matching:
            if query:
                title = "No apps match your search."
                detail = "Try another word or choose All categories."
            else:
                title = f"No apps in {selected_category} yet."
                detail = "Choose another category to see more applications."
            empty_state = ttk.Frame(self.catalog_grid, padding=24)
            empty_state.grid(row=0, column=0, columnspan=2, sticky="nsew")
            ttk.Label(empty_state, text=title, style="AppName.TLabel").pack(pady=(8, 4))
            ttk.Label(empty_state, text=detail, justify="center").pack()
            self._sync_buttons()
            return

        for index, (name, package, description, category) in enumerate(matching):
            row, column = divmod(index, 2)
            self.catalog_grid.rowconfigure(row, weight=1)
            self._add_application(
                self.catalog_grid,
                row=row,
                column=column,
                name=name,
                package=package,
                description=description,
                category=category,
            )
        self._sync_buttons()

    def _add_application(
        self,
        parent: ttk.Frame,
        *,
        row: int,
        column: int,
        name: str,
        package: str,
        description: str,
        category: str,
    ) -> None:
        card = ttk.LabelFrame(parent, padding=(13, 10))
        card.grid(row=row, column=column, sticky="nsew", padx=5, pady=5)
        card.columnconfigure(0, weight=1)
        card.rowconfigure(2, weight=1)

        ttk.Label(card, text=category.upper(), style="Category.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(card, text=name, style="AppName.TLabel").grid(
            row=1, column=0, sticky="w", pady=(3, 0)
        )
        ttk.Label(
            card,
            text=description,
            justify="left",
            wraplength=350,
        ).grid(row=2, column=0, sticky="nw", pady=(6, 8))

        controls = ttk.Frame(card)
        controls.grid(row=3, column=0, sticky="ew")
        controls.columnconfigure(0, weight=1)
        status = ttk.Label(controls, text="Checking…")
        status.grid(row=0, column=0, sticky="w")
        button = ttk.Button(
            controls,
            text="Install",
            command=lambda selected_package=package, selected_name=name: self._open_or_install(
                selected_package, selected_name
            ),
        )
        button.grid(row=0, column=1, sticky="e")
        self.buttons[package] = button
        self.statuses[package] = status

    def _refresh_installed(self) -> None:
        packages = [package for _name, package, _description, _category in APPLICATIONS]
        try:
            result = subprocess.run(
                [
                    "dpkg-query",
                    "-W",
                    "-f=${db:Status-Abbrev} ${binary:Package}\\n",
                    *packages,
                ],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            return

        installed: set[str] = set()
        for line in result.stdout.splitlines():
            fields = line.split(maxsplit=1)
            if len(fields) == 2 and fields[0].startswith("ii"):
                installed.add(fields[1].split(":", 1)[0])
        self.installed = installed
        for package in self.buttons:
            if package in installed:
                self.statuses[package].configure(text="Installed")
                self.buttons[package].configure(text="Open")
            else:
                self.statuses[package].configure(text="Available to install")
                self.buttons[package].configure(text="Install")
        self._sync_buttons()

    def _periodic_refresh(self) -> None:
        if not self.busy:
            self._refresh_installed()
        self.root.after(15000, self._periodic_refresh)

    def _sync_buttons(self) -> None:
        for package, button in self.buttons.items():
            button.configure(state="disabled" if self.busy else "normal")
        self.refresh_button.configure(state="disabled" if self.busy else "normal")

    def _open_or_install(self, package: str, name: str) -> None:
        if self.busy:
            return
        if package in self.installed:
            self._launch_application(package, name)
        else:
            self._install(package, name)

    def _launch_application(self, package: str, name: str) -> None:
        command = LAUNCH_COMMANDS.get(package)
        executable = shutil.which(command[0]) if command else None
        if not command or not executable:
            messagebox.showerror(
                APP_NAME,
                f"{name} is marked as installed, but its launcher could not be found.",
                parent=self.root,
            )
            self._refresh_installed()
            return
        try:
            subprocess.Popen(
                [executable, *command[1:]],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            messagebox.showerror(
                APP_NAME,
                f"Could not open {name}: {error}",
                parent=self.root,
            )

    def _install(self, package: str, name: str) -> None:
        if self.busy or package in self.installed:
            return
        pkexec = shutil.which("pkexec")
        if not pkexec:
            messagebox.showerror(
                APP_NAME,
                "The desktop authorization service is not available, so software cannot be installed.",
                parent=self.root,
            )
            return

        self.busy = True
        self._sync_buttons()
        self.status_label.configure(
            text=f"Refreshing the software list, then installing {name}. This may take a few minutes."
        )
        self.statuses[package].configure(text="Installing…")

        thread = threading.Thread(
            target=self._install_in_background,
            args=(pkexec, package, name),
            daemon=True,
        )
        thread.start()

    def _install_in_background(self, pkexec: str, package: str, name: str) -> None:
        apt = "/usr/bin/apt-get"
        env = "/usr/bin/env"
        prefix = [pkexec, env, "DEBIAN_FRONTEND=noninteractive", apt]
        try:
            update = subprocess.run(
                prefix + ["update"],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=900,
            )
            if update.returncode != 0:
                details = update.stderr.strip() or update.stdout.strip()
                raise RuntimeError(details or "Could not refresh the Debian software list.")

            install = subprocess.run(
                prefix + ["install", "--yes", "--no-install-recommends", package],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=1800,
            )
            if install.returncode != 0:
                details = install.stderr.strip() or install.stdout.strip()
                raise RuntimeError(details or f"Could not install {name}.")
            self.events.put((name, None))
        except subprocess.TimeoutExpired:
            self.events.put((name, f"Installing {name} took too long and was stopped. Try again."))
        except (OSError, RuntimeError) as error:
            self.events.put((name, str(error)[-3500:]))

    def _drain_events(self) -> None:
        try:
            while True:
                name, error = self.events.get_nowait()
                self.busy = False
                if error:
                    self.status_label.configure(text=f"Could not install {name}.")
                    self._refresh_installed()
                    messagebox.showerror(APP_NAME, error, parent=self.root)
                else:
                    self._refresh_installed()
                    self.status_label.configure(text=f"{name} was installed successfully.")
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)


def main() -> None:
    root = tk.Tk()
    ApplicationCatalog(root)
    root.mainloop()


if __name__ == "__main__":
    main()
