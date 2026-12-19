#!/usr/bin/env python3
"""A small graphical ClamAV scanner for Easy Debian."""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Any


APP_NAME = "Easy Debian Antivirus"
DATABASE_DIR = Path("/var/lib/clamav")
FRESHCLAM_SERVICE = "clamav-freshclam.service"
QUARANTINE_DIR = Path.home() / ".local" / "share" / "easy-debian-antivirus" / "quarantine"


class AntivirusApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue[tuple[str, Any, str | None]] = queue.Queue()
        self.busy = False

        self.root.title(APP_NAME)
        self.root.geometry("900x570")
        self.root.minsize(700, 460)
        self._build_ui()
        self._refresh_definition_status()
        self.root.after(100, self._drain_events)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("AppTitle.TLabel", font=("TkDefaultFont", 16, "bold"))
        style.configure("Section.TLabel", font=("TkDefaultFont", 11, "bold"))

        outer = ttk.Frame(self.root, padding=18)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="AppTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Update ClamAV definitions, scan files, and handle detected threats.",
        ).grid(row=1, column=0, sticky="w", pady=(3, 14))

        definitions = ttk.LabelFrame(outer, text="Virus definitions", padding=(12, 8))
        definitions.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        definitions.columnconfigure(0, weight=1)
        self.definition_label = ttk.Label(definitions, text="Checking definition database…")
        self.definition_label.grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.update_button = ttk.Button(
            definitions, text="Update definitions", command=self._request_update
        )
        self.update_button.grid(row=0, column=1, sticky="e")

        results_frame = ttk.LabelFrame(outer, text="Scan results", padding=10)
        results_frame.grid(row=3, column=0, sticky="nsew")
        results_frame.rowconfigure(0, weight=1)
        results_frame.columnconfigure(0, weight=1)

        self.results = ttk.Treeview(
            results_frame,
            columns=("file", "threat"),
            show="headings",
            selectmode="extended",
        )
        self.results.heading("file", text="Infected file")
        self.results.heading("threat", text="Detection")
        self.results.column("file", width=560, minwidth=200, stretch=True)
        self.results.column("threat", width=220, minwidth=140, stretch=True)
        self.results.grid(row=0, column=0, sticky="nsew")
        self.results.bind("<<TreeviewSelect>>", self._selection_changed)

        vertical = ttk.Scrollbar(results_frame, orient="vertical", command=self.results.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(results_frame, orient="horizontal", command=self.results.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.results.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

        actions = ttk.Frame(outer)
        actions.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        self.scan_file_button = ttk.Button(
            actions, text="Scan a file…", command=self._choose_file
        )
        self.scan_file_button.grid(row=0, column=0, padx=(0, 8))
        self.scan_folder_button = ttk.Button(
            actions, text="Scan a folder…", command=self._choose_folder
        )
        self.scan_folder_button.grid(row=0, column=1, padx=(0, 8))
        self.quarantine_button = ttk.Button(
            actions, text="Quarantine selected", command=self._quarantine_selected
        )
        self.quarantine_button.grid(row=0, column=2, padx=(0, 8))
        self.delete_button = ttk.Button(
            actions, text="Delete selected…", command=self._delete_selected
        )
        self.delete_button.grid(row=0, column=3)

        self.status_label = ttk.Label(outer, text="Choose a file or folder to scan.", anchor="w")
        self.status_label.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        self._sync_buttons()

    def _refresh_definition_status(self) -> None:
        databases: list[Path] = []
        for pattern in ("*.cvd", "*.cld"):
            databases.extend(DATABASE_DIR.glob(pattern))
        databases = [path for path in databases if path.is_file()]

        if not databases:
            self.definition_label.configure(
                text="Virus definitions are not downloaded yet. Connect to the internet and update."
            )
            return

        newest = max(databases, key=lambda path: path.stat().st_mtime)
        modified = datetime.fromtimestamp(newest.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        self.definition_label.configure(text=f"Definition files last changed: {modified}")

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        state = "disabled" if self.busy else "normal"
        self.update_button.configure(state=state)
        self.scan_file_button.configure(state=state)
        self.scan_folder_button.configure(state=state)
        has_selection = bool(self.results.selection()) and not self.busy
        self.quarantine_button.configure(state="normal" if has_selection else "disabled")
        self.delete_button.configure(state="normal" if has_selection else "disabled")

    def _selection_changed(self, _event: tk.Event) -> None:
        self._sync_buttons()

    def _run_in_background(self, name: str, operation: Callable[[], Any]) -> None:
        if self.busy:
            return
        self._set_busy(True)

        def run() -> None:
            try:
                self.events.put((name, operation(), None))
            except Exception as error:  # Report background failures in the window.
                self.events.put((name, None, str(error)))

        threading.Thread(target=run, daemon=True).start()

    def _drain_events(self) -> None:
        try:
            while True:
                name, result, error = self.events.get_nowait()
                self._set_busy(False)
                if error:
                    self.status_label.configure(text="The operation could not be completed.")
                    messagebox.showerror(APP_NAME, error, parent=self.root)
                elif name == "scan":
                    self._show_scan_result(result)
                elif name == "update":
                    self.status_label.configure(
                        text="FreshClam is checking for updated definitions in the background."
                    )
                    self.root.after(8000, self._refresh_definition_status)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)

    def _choose_file(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self.root, title="Choose a file to scan"
        )
        if selected:
            self._start_scan(Path(selected), recursive=False)

    def _choose_folder(self) -> None:
        selected = filedialog.askdirectory(
            parent=self.root, title="Choose a folder to scan", mustexist=True
        )
        if selected:
            self._start_scan(Path(selected), recursive=True)

    def _start_scan(self, target: Path, recursive: bool) -> None:
        for row in self.results.get_children():
            self.results.delete(row)
        self.status_label.configure(text=f"Scanning {target}…")
        self._run_in_background(
            "scan", lambda: self._scan(target, recursive=recursive)
        )

    @staticmethod
    def _scan(target: Path, recursive: bool) -> dict[str, Any]:
        command = ["clamscan", "--infected", "--no-summary"]
        if recursive:
            command.append("--recursive")
        command.extend(("--", str(target)))
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        findings: list[tuple[str, str]] = []
        for line in completed.stdout.splitlines():
            if not line.endswith(" FOUND"):
                continue
            entry = line[:-len(" FOUND")]
            if ": " in entry:
                filename, threat = entry.rsplit(": ", 1)
            else:
                filename, threat = str(target), entry
            findings.append((filename, threat))

        return {
            "target": str(target),
            "returncode": completed.returncode,
            "findings": findings,
            "output": completed.stderr.strip() or completed.stdout.strip(),
        }

    def _show_scan_result(self, result: dict[str, Any]) -> None:
        for filename, threat in result["findings"]:
            self.results.insert("", "end", values=(filename, threat))

        count = len(result["findings"])
        returncode = result["returncode"]
        if returncode == 0:
            self.status_label.configure(text=f"Scan complete. No threats found in {result['target']}.")
        elif returncode == 1 and count:
            self.status_label.configure(text=f"Scan complete. {count} detection(s) found.")
        else:
            self.status_label.configure(text="Scan finished with errors; some files may not have been checked.")
            details = result["output"] or "ClamAV could not complete the scan."
            messagebox.showwarning(APP_NAME, details[:2500], parent=self.root)
        self._sync_buttons()

    def _request_update(self) -> None:
        self.status_label.configure(text="Requesting a FreshClam definition update…")
        self._run_in_background("update", self._restart_freshclam)

    @staticmethod
    def _restart_freshclam() -> str:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            raise RuntimeError("The desktop authorization service (pkexec) is not available.")
        try:
            completed = subprocess.run(
                [pkexec, "/usr/bin/systemctl", "restart", FRESHCLAM_SERVICE],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("The FreshClam service did not respond in time.") from error

        if completed.returncode != 0:
            details = completed.stderr.strip() or completed.stdout.strip()
            if not details:
                details = "The update request was cancelled or could not be authorized."
            raise RuntimeError(details[:2500])
        return "started"

    def _selected_rows(self) -> list[tuple[str, str]]:
        selected: list[tuple[str, str]] = []
        for item in self.results.selection():
            values = self.results.item(item, "values")
            if len(values) == 2:
                selected.append((item, str(values[0])))
        return selected

    @staticmethod
    def _check_detected_file(filename: str) -> Path:
        path = Path(filename)
        if path.is_symlink() or not path.is_file():
            raise OSError(f"This detected path is no longer a regular file: {path}")
        return path

    @staticmethod
    def _quarantine_destination(source: Path) -> Path:
        if QUARANTINE_DIR.is_symlink():
            raise OSError(f"The quarantine folder must not be a symbolic link: {QUARANTINE_DIR}")
        QUARANTINE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(QUARANTINE_DIR, 0o700)

        candidate = QUARANTINE_DIR / source.name
        counter = 1
        while candidate.exists():
            candidate = QUARANTINE_DIR / f"{source.stem} ({counter}){source.suffix}"
            counter += 1
        return candidate

    def _quarantine_selected(self) -> None:
        selected = self._selected_rows()
        if not selected:
            return

        moved: list[str] = []
        failures: list[str] = []
        for item, filename in selected:
            try:
                source = self._check_detected_file(filename)
                destination = self._quarantine_destination(source)
                shutil.move(str(source), str(destination))
                moved.append(item)
            except OSError as error:
                failures.append(f"{filename}: {error}")

        for item in moved:
            self.results.delete(item)
        self.status_label.configure(
            text=f"Moved {len(moved)} file(s) to your private quarantine folder."
        )
        if failures:
            messagebox.showwarning(
                APP_NAME,
                "Some files could not be quarantined:\n\n" + "\n".join(failures[:10]),
                parent=self.root,
            )
        self._sync_buttons()

    def _delete_selected(self) -> None:
        selected = self._selected_rows()
        if not selected:
            return
        if not messagebox.askyesno(
            "Delete infected files permanently?",
            f"Permanently delete {len(selected)} selected file(s)? This cannot be undone.",
            icon="warning",
            parent=self.root,
        ):
            return

        deleted: list[str] = []
        failures: list[str] = []
        for item, filename in selected:
            try:
                source = self._check_detected_file(filename)
                source.unlink()
                deleted.append(item)
            except OSError as error:
                failures.append(f"{filename}: {error}")

        for item in deleted:
            self.results.delete(item)
        self.status_label.configure(text=f"Permanently deleted {len(deleted)} file(s).")
        if failures:
            messagebox.showwarning(
                APP_NAME,
                "Some files could not be deleted:\n\n" + "\n".join(failures[:10]),
                parent=self.root,
            )
        self._sync_buttons()


def main() -> None:
    root = tk.Tk()
    AntivirusApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
