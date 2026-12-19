#!/usr/bin/env python3
"""A read-only graphical storage analyzer for Easy Debian."""

from __future__ import annotations

import os
import queue
import shutil
import stat
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any


APP_NAME = "Easy Debian Disk Space Analyzer"
LARGE_MINIMUM_BYTES = 100 * 1024 * 1024
PROGRESS_INTERVAL = 25


def allocated_bytes(file_stat: os.stat_result) -> int:
    """Return allocated disk space when available, otherwise logical file size."""
    blocks = getattr(file_stat, "st_blocks", None)
    return blocks * 512 if blocks is not None else file_stat.st_size


def scan_folder(
    root: Path, events: queue.Queue[tuple[str, Any]]
) -> tuple[dict[str, int], dict[str, list[tuple[str, bool]]], int]:
    sizes: dict[str, int] = {}
    children: dict[str, list[tuple[str, bool]]] = {}
    errors = 0
    scanned_folders = 0

    def record_error(_error: OSError) -> None:
        nonlocal errors
        errors += 1

    for current, directories, filenames in os.walk(
        root, topdown=False, onerror=record_error, followlinks=False
    ):
        current_path = Path(current)
        directory_paths: list[Path] = []
        for name in directories:
            path = current_path / name
            try:
                if not path.is_symlink():
                    directory_paths.append(path)
            except OSError:
                errors += 1

        file_paths: list[Path] = []
        direct_file_bytes = 0
        for name in filenames:
            path = current_path / name
            try:
                file_stat = path.lstat()
                if stat.S_ISREG(file_stat.st_mode):
                    file_paths.append(path)
                    direct_file_bytes += allocated_bytes(file_stat)
            except OSError:
                errors += 1

        directory_paths.sort(key=lambda path: path.name.casefold())
        file_paths.sort(key=lambda path: path.name.casefold())
        child_entries = [(str(path), True) for path in directory_paths]
        child_entries.extend((str(path), False) for path in file_paths)
        children[str(current_path)] = child_entries

        total = direct_file_bytes
        for directory in directory_paths:
            total += sizes.get(str(directory), 0)
        sizes[str(current_path)] = total

        scanned_folders += 1
        if scanned_folders % PROGRESS_INTERVAL == 0:
            events.put(
                (
                    "progress",
                    f"Scanned {scanned_folders:,} folders… {current_path.name or current_path}",
                )
            )

    return sizes, children, errors


def format_size(size: int) -> str:
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    value = float(size)
    for unit in units[:-1]:
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} {units[-1]}"


class DiskSpaceAnalyzer:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.scan_path = Path.home().resolve()
        self.sizes: dict[str, int] = {}
        self.children: dict[str, list[tuple[str, bool]]] = {}
        self.directories: set[str] = set()
        self.loaded: set[str] = set()
        self.large_threshold = LARGE_MINIMUM_BYTES
        self.placeholder_number = 0
        self.scanning = False

        self.root.title(APP_NAME)
        self.root.geometry("900x620")
        self.root.minsize(680, 460)
        self._build_ui()
        self._start_scan(self.scan_path)
        self.root.after(100, self._drain_events)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("AppTitle.TLabel", font=("TkDefaultFont", 17, "bold"))
        style.configure("Large.Treeview", font=("TkDefaultFont", 9, "bold"))

        outer = ttk.Frame(self.root, padding=18)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="AppTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )

        path_controls = ttk.Frame(outer)
        path_controls.grid(row=1, column=0, sticky="ew", pady=(10, 8))
        path_controls.columnconfigure(0, weight=1)
        self.path_label = ttk.Label(path_controls, text="Analyzing your home folder")
        self.path_label.grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.choose_button = ttk.Button(
            path_controls, text="Choose folder…", command=self._choose_folder
        )
        self.choose_button.grid(row=0, column=1, padx=(0, 8))
        self.scan_button = ttk.Button(
            path_controls, text="Scan again", command=self._rescan
        )
        self.scan_button.grid(row=0, column=2)

        ttk.Label(
            outer,
            text=(
                "Folders and files are sorted by size. Large entries are highlighted at "
                "100 MiB or 10% of the scanned total, whichever is greater."
            ),
            wraplength=850,
        ).grid(row=2, column=0, sticky="w", pady=(0, 8))

        results = ttk.LabelFrame(outer, text="Storage breakdown", padding=8)
        results.grid(row=3, column=0, sticky="nsew")
        results.rowconfigure(0, weight=1)
        results.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            results,
            columns=("kind", "size", "share", "large"),
            show="tree headings",
            selectmode="browse",
        )
        self.tree.heading("#0", text="Folder or file")
        self.tree.heading("kind", text="Type")
        self.tree.heading("size", text="Used")
        self.tree.heading("share", text="Of scanned total")
        self.tree.heading("large", text="")
        self.tree.column("#0", width=420, minwidth=180, stretch=True)
        self.tree.column("kind", width=80, minwidth=70, stretch=False, anchor="w")
        self.tree.column("size", width=110, minwidth=90, stretch=False, anchor="e")
        self.tree.column("share", width=120, minwidth=100, stretch=False, anchor="e")
        self.tree.column("large", width=95, minwidth=80, stretch=False, anchor="center")
        self.tree.tag_configure("large", font=("TkDefaultFont", 9, "bold"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewOpen>>", self._on_tree_open)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        vertical = ttk.Scrollbar(results, orient="vertical", command=self.tree.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(results, orient="horizontal", command=self.tree.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

        footer = ttk.Frame(outer)
        footer.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        footer.columnconfigure(0, weight=1)
        self.status = ttk.Label(footer, text="Choose a folder to analyze.", wraplength=590)
        self.status.grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.open_button = ttk.Button(
            footer,
            text="Open in file manager",
            command=self._open_selected,
            state="disabled",
        )
        self.open_button.grid(row=0, column=1, sticky="e")
        ttk.Label(
            outer,
            text="This tool only measures storage and opens folders. It never deletes files.",
        ).grid(row=5, column=0, sticky="w", pady=(8, 0))

    def _choose_folder(self) -> None:
        selected = filedialog.askdirectory(
            parent=self.root,
            title="Choose a folder to analyze",
            initialdir=str(self.scan_path),
            mustexist=True,
        )
        if selected:
            self._start_scan(Path(selected))

    def _rescan(self) -> None:
        self._start_scan(self.scan_path)

    def _start_scan(self, path: Path) -> None:
        if self.scanning:
            return
        try:
            resolved = path.resolve(strict=True)
        except OSError as error:
            messagebox.showerror(APP_NAME, f"Could not open that folder.\n\n{error}", parent=self.root)
            return
        if not resolved.is_dir():
            messagebox.showerror(APP_NAME, "Choose a folder to analyze.", parent=self.root)
            return

        self.scan_path = resolved
        self.scanning = True
        self.path_label.configure(text=f"Analyzing: {self.scan_path}")
        self.status.configure(text="Starting scan…")
        self.choose_button.configure(state="disabled")
        self.scan_button.configure(state="disabled")
        self.open_button.configure(state="disabled")
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.sizes.clear()
        self.children.clear()
        self.directories.clear()
        self.loaded.clear()

        threading.Thread(target=self._scan_worker, args=(resolved,), daemon=True).start()

    def _scan_worker(self, path: Path) -> None:
        try:
            sizes, children, errors = scan_folder(path, self.events)
            self.events.put(("complete", (sizes, children, errors)))
        except Exception as error:
            self.events.put(("error", str(error)))

    def _drain_events(self) -> None:
        try:
            while True:
                event, payload = self.events.get_nowait()
                if event == "progress":
                    self.status.configure(text=str(payload))
                elif event == "complete":
                    sizes, children, errors = payload
                    self._show_results(sizes, children, errors)
                elif event == "error":
                    self._finish_with_error(str(payload))
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _show_results(
        self,
        sizes: dict[str, int],
        children: dict[str, list[tuple[str, bool]]],
        errors: int,
    ) -> None:
        self.sizes = sizes
        self.children = children
        self.directories = set(children)
        total = sizes.get(str(self.scan_path))
        if total is None:
            self._finish_with_error("The selected folder could not be read.")
            return

        self.large_threshold = max(LARGE_MINIMUM_BYTES, int(total * 0.10))
        self._insert_item("", str(self.scan_path), True)
        self._populate_children(str(self.scan_path))
        self.tree.item(str(self.scan_path), open=True)
        self.tree.selection_set(str(self.scan_path))
        self.tree.focus(str(self.scan_path))

        summary = f"Scanned total: {format_size(total)}. Large items: {format_size(self.large_threshold)} or more."
        if errors:
            summary += f" Skipped {errors:,} item(s) that could not be read."
        self.status.configure(text=summary)
        self._finish_scan_controls()

    def _finish_with_error(self, detail: str) -> None:
        self.status.configure(text="The folder could not be analyzed.")
        self._finish_scan_controls()
        messagebox.showerror(APP_NAME, detail, parent=self.root)

    def _finish_scan_controls(self) -> None:
        self.scanning = False
        self.choose_button.configure(state="normal")
        self.scan_button.configure(state="normal")

    def _insert_item(self, parent: str, path: str, is_directory: bool) -> None:
        size = self.sizes.get(path, 0)
        total = self.sizes.get(str(self.scan_path), 0)
        share = f"{size / total:.1%}" if total else "0.0%"
        is_large = path != str(self.scan_path) and size >= self.large_threshold
        name = Path(path).name or path
        kind = "Folder" if is_directory else "File"
        tags = ("large",) if is_large else ()
        self.tree.insert(
            parent,
            "end",
            iid=path,
            text=name,
            values=(kind, format_size(size), share, "Large" if is_large else ""),
            tags=tags,
        )
        if is_directory and self.children.get(path):
            self.placeholder_number += 1
            self.tree.insert(
                path,
                "end",
                iid=f"placeholder-{self.placeholder_number}",
                text=" ",
                values=("", "", "", ""),
            )

    def _populate_children(self, path: str) -> None:
        if path in self.loaded:
            return
        for item in self.tree.get_children(path):
            self.tree.delete(item)
        self.loaded.add(path)
        ordered = sorted(
            self.children.get(path, []),
            key=lambda item: (
                -self.sizes.get(item[0], 0),
                not item[1],
                Path(item[0]).name.casefold(),
            ),
        )
        for child_path, is_directory in ordered:
            self._insert_item(path, child_path, is_directory)

    def _on_tree_open(self, _event: tk.Event) -> None:
        selected = self.tree.focus()
        if selected in self.directories:
            self._populate_children(selected)

    def _on_tree_select(self, _event: tk.Event) -> None:
        selected = self.tree.selection()
        self.open_button.configure(state="normal" if selected and selected[0] in self.sizes else "disabled")

    def _open_selected(self) -> None:
        selected = self.tree.selection()
        if not selected or selected[0] not in self.sizes:
            return
        selected_path = Path(selected[0])
        folder = selected_path if selected[0] in self.directories else selected_path.parent
        file_manager = shutil.which("thunar") or shutil.which("xdg-open")
        if not file_manager:
            messagebox.showerror(
                APP_NAME,
                "The file manager is not available on this system.",
                parent=self.root,
            )
            return
        try:
            subprocess.Popen(
                [file_manager, str(folder)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            messagebox.showerror(
                APP_NAME,
                f"Could not open the folder in the file manager.\n\n{error}",
                parent=self.root,
            )


def main() -> None:
    root = tk.Tk()
    DiskSpaceAnalyzer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
