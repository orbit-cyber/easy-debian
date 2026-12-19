#!/usr/bin/env python3
"""A private, local clipboard history panel for Easy Debian."""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any


APP_NAME = "Easy Debian Clipboard History"
MAX_HISTORY = 30
POLL_INTERVAL_MS = 800


def history_file_path() -> Path:
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return data_home / "easy-debian" / "clipboard-history.json"


class ClipboardHistory:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.history_file = history_file_path()
        self.entries, self.load_error = self._load_history()
        self.entries_by_iid: dict[str, dict[str, str]] = {}
        self.last_clipboard: object = object()
        self.poll_after_id: str | None = None

        self.root.title(APP_NAME)
        self.root.geometry("960x680")
        self.root.minsize(720, 540)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self._build_ui()
        self._refresh_history(select_first=True)
        if self.load_error:
            self._set_status("Saved history could not be read. New copies will be saved locally.")
        else:
            self._set_status("Watching copied text while this panel is open.")
        self.poll_after_id = self.root.after(250, self._poll_clipboard)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("ClipboardTitle.TLabel", font=("TkDefaultFont", 20, "bold"))

        outer = ttk.Frame(self.root, padding=22)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=3)
        outer.rowconfigure(4, weight=2)

        ttk.Label(outer, text=APP_NAME, style="ClipboardTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Review recent text and copy an entry back to your clipboard.",
            wraplength=900,
        ).grid(row=1, column=0, sticky="w", pady=(4, 12))

        self.privacy_note = tk.Frame(
            outer,
            background="#fff7df",
            highlightbackground="#f0d98d",
            highlightthickness=1,
            padx=12,
            pady=9,
        )
        self.privacy_note.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        tk.Label(
            self.privacy_note,
            text=(
                "Privacy note: copied text is stored only in your user account. "
                "Passwords and other sensitive text may be retained. Close this panel "
                "to stop recording, or clear history to remove saved entries."
            ),
            background="#fff7df",
            foreground="#6b4b12",
            justify="left",
            wraplength=880,
        ).pack(anchor="w")

        history_frame = ttk.LabelFrame(outer, text="Recent copied text", padding=10)
        history_frame.grid(row=3, column=0, sticky="nsew")
        history_frame.rowconfigure(0, weight=1)
        history_frame.columnconfigure(0, weight=1)

        self.history_tree = ttk.Treeview(
            history_frame,
            columns=("copied", "preview"),
            show="headings",
            selectmode="browse",
        )
        self.history_tree.heading("copied", text="Copied")
        self.history_tree.heading("preview", text="Text")
        self.history_tree.column("copied", width=145, minwidth=130, stretch=False)
        self.history_tree.column("preview", width=650, minwidth=260, stretch=True)
        self.history_tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            history_frame, orient="vertical", command=self.history_tree.yview
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        self.history_tree.bind("<<TreeviewSelect>>", self._show_selected)
        self.history_tree.bind("<Double-1>", self._copy_selected)

        preview_frame = ttk.LabelFrame(outer, text="Selected text", padding=10)
        preview_frame.grid(row=4, column=0, sticky="nsew", pady=(12, 0))
        preview_frame.rowconfigure(0, weight=1)
        preview_frame.columnconfigure(0, weight=1)
        self.preview = tk.Text(
            preview_frame,
            height=5,
            wrap="word",
            relief="solid",
            borderwidth=1,
            padx=8,
            pady=7,
            state="disabled",
        )
        self.preview.grid(row=0, column=0, sticky="nsew")
        preview_scrollbar = ttk.Scrollbar(
            preview_frame, orient="vertical", command=self.preview.yview
        )
        preview_scrollbar.grid(row=0, column=1, sticky="ns")
        self.preview.configure(yscrollcommand=preview_scrollbar.set)

        footer = ttk.Frame(outer)
        footer.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        footer.columnconfigure(0, weight=1)
        self.status_label = ttk.Label(footer, text="")
        self.status_label.grid(row=0, column=0, sticky="w")
        self.clear_button = ttk.Button(
            footer, text="Clear history", command=self.clear_history
        )
        self.clear_button.grid(row=0, column=1, padx=(8, 0))
        self.copy_button = ttk.Button(
            footer,
            text="Copy selected",
            command=self._copy_selected,
            state="disabled",
        )
        self.copy_button.grid(row=0, column=2, padx=(8, 0))


    def _load_history(self) -> tuple[list[dict[str, str]], bool]:
        try:
            raw = self.history_file.read_text(encoding="utf-8")
        except FileNotFoundError:
            return [], False
        except OSError:
            return [], True

        try:
            data: Any = json.loads(raw)
        except json.JSONDecodeError:
            return [], True
        if not isinstance(data, list):
            return [], True

        entries: list[dict[str, str]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            text = item.get("text")
            copied_at = item.get("copied_at")
            if isinstance(text, str) and text and isinstance(copied_at, str):
                entries.append({"text": text, "copied_at": copied_at})
        return entries[:MAX_HISTORY], False

    def _save_history(self) -> bool:
        temporary = self.history_file.with_name(self.history_file.name + ".tmp")
        descriptor: int | None = None
        try:
            self.history_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                0o600,
            )
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as history_file:
                descriptor = None
                json.dump(self.entries, history_file, ensure_ascii=False, indent=2)
                history_file.write("\n")
                history_file.flush()
                os.fsync(history_file.fileno())
            os.replace(temporary, self.history_file)
            return True
        except OSError:
            if descriptor is not None:
                os.close(descriptor)
            try:
                temporary.unlink()
            except OSError:
                pass
            return False

    def _refresh_history(self, *, select_first: bool = False) -> None:
        selected_text = self._selected_entry_text()
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        self.entries_by_iid.clear()

        selected_iid = None
        for index, entry in enumerate(self.entries):
            iid = f"history-{index}"
            self.entries_by_iid[iid] = entry
            self.history_tree.insert(
                "",
                "end",
                iid=iid,
                values=(self._format_time(entry["copied_at"]), self._preview_text(entry["text"])),
            )
            if selected_text is not None and entry["text"] == selected_text:
                selected_iid = iid

        if selected_iid is None and select_first and self.entries:
            selected_iid = "history-0"
        if selected_iid is not None:
            self.history_tree.selection_set(selected_iid)
            self.history_tree.focus(selected_iid)
            self.history_tree.see(selected_iid)
            self._show_selected()
        else:
            self._set_preview("")
            self.copy_button.configure(state="disabled")
        self.clear_button.configure(state="normal" if self.entries else "disabled")

    @staticmethod
    def _format_time(value: str) -> str:
        try:
            return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            return value

    @staticmethod
    def _preview_text(text: str) -> str:
        preview = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "  ↵  ")
        preview = "".join(character if character.isprintable() else "�" for character in preview)
        return preview if len(preview) <= 180 else preview[:177] + "…"

    def _selected_entry_text(self) -> str | None:
        selection = self.history_tree.selection() if hasattr(self, "history_tree") else ()
        if not selection:
            return None
        entry = self.entries_by_iid.get(selection[0])
        return entry["text"] if entry else None

    def _show_selected(self, _event: tk.Event[Any] | None = None) -> None:
        selection = self.history_tree.selection()
        entry = self.entries_by_iid.get(selection[0]) if selection else None
        if not entry:
            self._set_preview("")
            self.copy_button.configure(state="disabled")
            return
        self._set_preview(entry["text"])
        self.copy_button.configure(state="normal")

    def _set_preview(self, text: str) -> None:
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", text)
        self.preview.configure(state="disabled")

    def _set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def _record_text(self, text: str) -> None:
        if not text:
            return
        if self.entries and self.entries[0]["text"] == text:
            return
        self.entries = [entry for entry in self.entries if entry["text"] != text]
        self.entries.insert(
            0,
            {"text": text, "copied_at": datetime.now().isoformat(timespec="seconds")},
        )
        self.entries = self.entries[:MAX_HISTORY]
        self._refresh_history(select_first=True)
        if self._save_history():
            self._set_status("New text saved locally.")
        else:
            self._set_status("Could not save history to your account; this entry is temporary.")

    def _read_clipboard(self) -> str | None:
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return None

    def _poll_clipboard(self) -> None:
        self.poll_after_id = None
        text = self._read_clipboard()
        if text is not None and text != self.last_clipboard:
            self.last_clipboard = text
            self._record_text(text)
        self.poll_after_id = self.root.after(POLL_INTERVAL_MS, self._poll_clipboard)

    def _copy_selected(self, _event: tk.Event[Any] | None = None) -> None:
        selection = self.history_tree.selection()
        entry = self.entries_by_iid.get(selection[0]) if selection else None
        if not entry:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(entry["text"])
            self.root.update_idletasks()
        except tk.TclError as error:
            self._set_status(f"Could not copy this entry: {error}")
            return
        self.last_clipboard = entry["text"]
        self._record_text(entry["text"])
        self._set_status("Copied the selected text to your clipboard.")

    def clear_history(self) -> None:
        if not self.entries:
            return
        if not messagebox.askyesno(
            APP_NAME,
            "Clear all saved clipboard history? This cannot be undone.",
            parent=self.root,
        ):
            return

        previous_entries = self.entries
        self.entries = []
        if not self._save_history():
            self.entries = previous_entries
            self._refresh_history()
            self._set_status("Could not clear the saved history file.")
            return

        self.last_clipboard = self._read_clipboard()
        self._refresh_history()
        self._set_status("History cleared. Monitoring continues while this panel is open.")

    def close(self) -> None:
        if self.poll_after_id is not None:
            self.root.after_cancel(self.poll_after_id)
            self.poll_after_id = None
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ClipboardHistory(root)
    root.mainloop()


if __name__ == "__main__":
    main()
