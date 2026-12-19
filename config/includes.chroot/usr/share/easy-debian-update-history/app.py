#!/usr/bin/env python3
"""Show completed Debian package changes in a readable history view."""

from __future__ import annotations

import gzip
import json
import re
import shutil
import subprocess
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk
from typing import Any


APP_NAME = "Easy Debian Update History"
APT_HISTORY = Path("/var/log/apt")
CHANGE_FIELDS = {"Install", "Upgrade", "Downgrade", "Reinstall", "Remove", "Purge"}
PACKAGE_PATTERN = re.compile(r"([^\s,]+)\s+\(([^()]*)\)")
CHANGE_LABELS = {
    "Install": "Installed",
    "Upgrade": "Updated",
    "Downgrade": "Downgraded",
    "Reinstall": "Reinstalled",
    "Remove": "Removed",
    "Purge": "Removed (purged)",
}


def _format_package_detail(action: str, raw_detail: str) -> str:
    versions = [part.strip() for part in raw_detail.split(",") if part.strip()]
    if not versions:
        return ""
    if action in {"Upgrade", "Downgrade"} and len(versions) >= 2:
        return f"{versions[0]} → {versions[1]}"
    if action == "Install":
        version = next(
            (
                part
                for part in versions
                if part.casefold() not in {"automatic", "manual", "none", "(none)"}
                and not part.startswith("[")
            ),
            "",
        )
        return f"version {version}" if version else ""
    if action in {"Remove", "Purge"}:
        return f"removed ({versions[0]})"
    return ", ".join(versions)


def parse_history(text: str) -> list[dict[str, Any]]:
    """Parse completed, package-changing transactions from an APT history log."""
    transactions: list[dict[str, Any]] = []
    current: dict[str, Any] = {"actions": []}
    active_action: int | None = None

    def finish_transaction() -> None:
        nonlocal current, active_action
        changes: list[tuple[str, str, str]] = []
        for action, value in current["actions"]:
            for match in PACKAGE_PATTERN.finditer(value):
                package, raw_detail = match.groups()
                changes.append((action, package, _format_package_detail(action, raw_detail)))
        if current.get("start") and current.get("end") and changes:
            transactions.append(
                {
                    "start": current["start"],
                    "changes": changes,
                }
            )
        current = {"actions": []}
        active_action = None

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            finish_transaction()
            continue
        if line.startswith("Start-Date:") and current.get("start"):
            finish_transaction()

        field = re.match(r"^([A-Za-z][A-Za-z-]*):\s*(.*)$", line)
        if field:
            name, value = field.groups()
            if name == "Start-Date":
                current["start"] = value.strip()
                active_action = None
            elif name == "End-Date":
                current["end"] = value.strip()
                active_action = None
            elif name in CHANGE_FIELDS:
                current["actions"].append((name, value.strip()))
                active_action = len(current["actions"]) - 1
            else:
                active_action = None
        elif active_action is not None:
            action, value = current["actions"][active_action]
            current["actions"][active_action] = (action, f"{value} {line.strip()}".strip())

    finish_transaction()
    return transactions


def read_history() -> tuple[list[dict[str, Any]], bool]:
    """Read current and rotated APT history logs, requesting access if needed."""
    log_contents: list[str] = []
    had_read_error = False
    permission_denied = False
    try:
        paths = list(APT_HISTORY.glob("history.log*"))
    except OSError:
        return [], True

    for path in paths:
        try:
            opener = gzip.open if path.name.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as history_file:
                log_contents.append(history_file.read())
        except PermissionError:
            permission_denied = True
            had_read_error = True
        except (OSError, EOFError):
            had_read_error = True

    if permission_denied:
        pkexec = shutil.which("pkexec")
        helper = Path(__file__).with_name("read_logs.py")
        if not pkexec or not helper.is_file():
            return [], True
        try:
            result = subprocess.run(
                [pkexec, "/usr/bin/python3", str(helper)],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            return [], True
        if result.returncode != 0:
            return [], True
        try:
            payload = json.loads(result.stdout)
            log_contents = payload["logs"]
            had_read_error = bool(payload.get("had_read_error", False))
            if not isinstance(log_contents, list) or not all(
                isinstance(content, str) for content in log_contents
            ):
                return [], True
        except (json.JSONDecodeError, KeyError, TypeError):
            return [], True

    transactions = [
        transaction
        for content in log_contents
        for transaction in parse_history(content)
    ]

    def applied_time(transaction: dict[str, Any]) -> datetime:
        try:
            return datetime.strptime(transaction["start"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return datetime.min

    transactions.sort(key=applied_time, reverse=True)
    return transactions, had_read_error


class UpdateHistory:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("940x640")
        self.root.minsize(700, 460)

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("HistoryTitle.TLabel", font=("TkDefaultFont", 19, "bold"))

        outer = ttk.Frame(root, padding=20)
        outer.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="HistoryTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Completed Debian package changes, with the packages and versions that changed.",
            wraplength=860,
        ).grid(row=1, column=0, sticky="w", pady=(5, 14))

        self.history_area = ttk.Frame(outer)
        self.history_area.grid(row=2, column=0, sticky="nsew")
        self.history_area.rowconfigure(0, weight=1)
        self.history_area.columnconfigure(0, weight=1)
        self._show_history()

    def _show_history(self) -> None:
        transactions, had_read_error = read_history()
        if not transactions:
            if had_read_error:
                message = (
                    "Update history could not be read. Check that Debian's package history "
                    "logs are available."
                )
            else:
                message = (
                    "No completed update history is available yet. Completed package changes "
                    "made through Debian's package manager will appear here."
                )
            ttk.Label(
                self.history_area,
                text=message,
                justify="center",
                wraplength=600,
            ).grid(row=0, column=0, sticky="nsew", padx=24, pady=24)
            return

        columns = ("change", "package")
        history_tree = ttk.Treeview(self.history_area, columns=columns, show="tree headings")
        history_tree.heading("#0", text="Applied")
        history_tree.heading("change", text="Change")
        history_tree.heading("package", text="Package and version")
        history_tree.column("#0", width=230, stretch=False)
        history_tree.column("change", width=145, stretch=False)
        history_tree.column("package", width=500, stretch=True)
        scrollbar = ttk.Scrollbar(
            self.history_area, orient="vertical", command=history_tree.yview
        )
        history_tree.configure(yscrollcommand=scrollbar.set)
        history_tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        for transaction in transactions:
            try:
                applied = datetime.strptime(
                    transaction["start"], "%Y-%m-%d %H:%M:%S"
                ).strftime("%Y-%m-%d %H:%M")
            except ValueError:
                applied = transaction["start"]
            changes = transaction["changes"]
            parent = history_tree.insert(
                "",
                "end",
                text=f"{applied} — {len(changes)} package changes",
                open=True,
            )
            for action, package, detail in changes:
                package_text = f"{package} ({detail})" if detail else package
                history_tree.insert(
                    parent,
                    "end",
                    text="",
                    values=(CHANGE_LABELS.get(action, action), package_text),
                )


def main() -> None:
    root = tk.Tk()
    UpdateHistory(root)
    root.mainloop()


if __name__ == "__main__":
    main()
