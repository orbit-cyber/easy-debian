#!/usr/bin/env python3
"""Show basic system details for Easy Debian users."""

from __future__ import annotations

import os
import platform
import shlex
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import ttk


APP_NAME = "Easy Debian System Information"
DETAILS = (
    ("Debian release", "debian_release"),
    ("Desktop environment", "desktop_environment"),
    ("Processor", "processor"),
    ("Memory", "memory"),
    ("System storage", "storage"),
    ("Network", "network"),
)


def read_debian_release() -> str:
    os_release = Path("/etc/os-release")
    try:
        lines = os_release.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "Not available"

    values: dict[str, str] = {}
    for line in lines:
        key, separator, raw_value = line.partition("=")
        if not separator:
            continue
        try:
            parsed = shlex.split(raw_value, posix=True)
            values[key] = parsed[0] if parsed else ""
        except ValueError:
            values[key] = raw_value.strip("\"'")

    return values.get("PRETTY_NAME") or values.get("VERSION_ID") or "Not available"


def desktop_environment() -> str:
    name = (
        os.environ.get("XDG_CURRENT_DESKTOP")
        or os.environ.get("XDG_SESSION_DESKTOP")
        or os.environ.get("DESKTOP_SESSION")
    )
    if not name:
        return "Not available"

    name = name.split(":", 1)[0].strip()
    known_names = {
        "xfce": "Xfce",
        "gnome": "GNOME",
        "kde": "KDE Plasma",
        "plasma": "KDE Plasma",
        "lxde": "LXDE",
        "lxqt": "LXQt",
        "mate": "MATE",
        "cinnamon": "Cinnamon",
    }
    return known_names.get(name.casefold(), name)


def processor_info() -> str:
    model = ""
    try:
        for line in Path("/proc/cpuinfo").read_text(
            encoding="utf-8", errors="replace"
        ).splitlines():
            key, separator, value = line.partition(":")
            if not separator or key.strip().casefold() not in {
                "model name",
                "hardware",
                "processor",
            }:
                continue
            candidate = value.strip()
            if candidate and not candidate.isdigit():
                model = candidate
                break
    except OSError:
        pass

    architecture = platform.machine().strip()
    if model and architecture and architecture.casefold() not in model.casefold():
        return f"{model} ({architecture})"
    return model or architecture or "Not available"


def memory_capacity() -> str:
    try:
        for line in Path("/proc/meminfo").read_text(
            encoding="utf-8", errors="replace"
        ).splitlines():
            if line.startswith("MemTotal:"):
                kibibytes = int(line.split()[1])
                gibibytes = kibibytes / (1024 * 1024)
                return f"{gibibytes:.1f} GiB"
    except (OSError, ValueError, IndexError):
        pass
    return "Not available"


def _format_capacity(byte_count: int) -> str:
    gibibytes = byte_count / (1024 ** 3)
    if gibibytes >= 1024:
        return f"{gibibytes / 1024:.1f} TiB"
    return f"{gibibytes:.1f} GiB"


def storage_capacity() -> str:
    try:
        usage = shutil.disk_usage("/")
    except OSError:
        return "Not available"
    return f"{_format_capacity(usage.total)} total ({_format_capacity(usage.free)} available)"


def network_status() -> str:
    nmcli = shutil.which("nmcli")
    if not nmcli:
        return "Status unavailable"
    try:
        result = subprocess.run(
            [nmcli, "-t", "-f", "TYPE,STATE", "device", "status"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "Status unavailable"
    if result.returncode != 0:
        return "Status unavailable"

    connected_types: list[str] = []
    for line in result.stdout.splitlines():
        device_type, separator, state = line.partition(":")
        if not separator or not state.strip().casefold().startswith("connected"):
            continue
        label = {
            "wifi": "Wi-Fi",
            "ethernet": "Ethernet",
        }.get(device_type.strip().casefold(), device_type.strip().replace("-", " ").title())
        if label and label not in connected_types:
            connected_types.append(label)

    if connected_types:
        return f"Connected ({', '.join(connected_types)})"
    return "Not connected"


def collect_system_details() -> dict[str, str]:
    return {
        "debian_release": read_debian_release(),
        "desktop_environment": desktop_environment(),
        "processor": processor_info(),
        "memory": memory_capacity(),
        "storage": storage_capacity(),
        "network": network_status(),
    }


class SystemInformation:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.details = collect_system_details()
        self.root.title(APP_NAME)
        self.root.geometry("820x540")
        self.root.minsize(650, 460)

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("InfoTitle.TLabel", font=("TkDefaultFont", 19, "bold"))
        style.configure("InfoKey.TLabel", font=("TkDefaultFont", 10, "bold"))

        outer = ttk.Frame(root, padding=22)
        outer.grid(row=0, column=0, sticky="nsew")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        ttk.Label(outer, text=APP_NAME, style="InfoTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="A quick overview of your Debian computer. Copy these details when asking for support.",
            wraplength=740,
        ).grid(row=1, column=0, sticky="w", pady=(5, 16))

        details_frame = ttk.LabelFrame(outer, text="System details", padding=(16, 12))
        details_frame.grid(row=2, column=0, sticky="nsew")
        details_frame.columnconfigure(1, weight=1)

        for row, (label, key) in enumerate(DETAILS):
            ttk.Label(details_frame, text=label, style="InfoKey.TLabel").grid(
                row=row, column=0, sticky="nw", padx=(0, 18), pady=12
            )
            ttk.Label(
                details_frame,
                text=self.details[key],
                wraplength=560,
                justify="left",
            ).grid(row=row, column=1, sticky="nw", pady=12)

        footer = ttk.Frame(outer)
        footer.grid(row=3, column=0, sticky="ew", pady=(14, 0))
        footer.columnconfigure(0, weight=1)
        self.copy_status = ttk.Label(footer, text="")
        self.copy_status.grid(row=0, column=0, sticky="w")
        ttk.Button(footer, text="Copy details", command=self.copy_details).grid(
            row=0, column=1, sticky="e"
        )

    def copy_details(self) -> None:
        report = "System information\n" + "\n".join(
            f"{label}: {self.details[key]}" for label, key in DETAILS
        )
        self.root.clipboard_clear()
        self.root.clipboard_append(report)
        self.root.update_idletasks()
        self.copy_status.configure(text="System details copied to the clipboard.")


def main() -> None:
    root = tk.Tk()
    SystemInformation(root)
    root.mainloop()


if __name__ == "__main__":
    main()
