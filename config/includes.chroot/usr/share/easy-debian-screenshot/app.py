#!/usr/bin/env python3
"""A small graphical screenshot tool for Easy Debian."""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


APP_NAME = "Screenshot and Snipping Tool"


class ScreenshotTool:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.results: queue.Queue[tuple[int, str, str | None]] = queue.Queue()

        self.root.title(APP_NAME)
        self.root.geometry("560x390")
        self.root.minsize(520, 360)
        self._build_ui()
        self.root.after(100, self._drain_results)

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("AppTitle.TLabel", font=("TkDefaultFont", 16, "bold"))

        outer = ttk.Frame(self.root, padding=20)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        ttk.Label(outer, text=APP_NAME, style="AppTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            outer,
            text="Capture the whole screen, the active window, or a selected region.",
            wraplength=500,
        ).grid(row=1, column=0, sticky="w", pady=(5, 14))

        capture_frame = ttk.LabelFrame(outer, text="What to capture", padding=(12, 8))
        capture_frame.grid(row=2, column=0, sticky="ew")
        capture_frame.columnconfigure(0, weight=1)
        self.mode = tk.StringVar(value="fullscreen")
        for row, (value, label) in enumerate(
            (
                ("fullscreen", "Entire screen"),
                ("window", "Active window"),
                ("region", "Selected region"),
            )
        ):
            ttk.Radiobutton(
                capture_frame, text=label, variable=self.mode, value=value
            ).grid(row=row, column=0, sticky="w", pady=2)

        options = ttk.Frame(outer)
        options.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(options, text="Delay before capture:").grid(row=0, column=0, sticky="w")
        self.delay = ttk.Spinbox(options, from_=0, to=60, width=5, wrap=True)
        self.delay.set("0")
        self.delay.grid(row=0, column=1, sticky="w", padx=(8, 5))
        ttk.Label(options, text="seconds (up to 60)").grid(row=0, column=2, sticky="w")

        ttk.Label(
            outer,
            text=(
                "For Active window, the focused window is captured. Add a delay if you "
                "need time to switch to it. Selected region lets you drag around an area."
            ),
            wraplength=500,
            justify="left",
        ).grid(row=4, column=0, sticky="w", pady=(8, 12))

        output_frame = ttk.LabelFrame(outer, text="After capture", padding=(12, 8))
        output_frame.grid(row=5, column=0, sticky="ew")
        self.output = tk.StringVar(value="save")
        ttk.Radiobutton(
            output_frame, text="Save as a PNG file", variable=self.output, value="save"
        ).grid(row=0, column=0, sticky="w", padx=(0, 18))
        ttk.Radiobutton(
            output_frame, text="Copy to clipboard", variable=self.output, value="clipboard"
        ).grid(row=0, column=1, sticky="w")

        actions = ttk.Frame(outer)
        actions.grid(row=6, column=0, sticky="ew", pady=(14, 0))
        actions.columnconfigure(0, weight=1)
        self.status = ttk.Label(actions, text="Ready")
        self.status.grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.capture_button = ttk.Button(
            actions, text="Take screenshot", command=self._capture
        )
        self.capture_button.grid(row=0, column=1, sticky="e")

    def _capture(self) -> None:
        try:
            delay = int(self.delay.get())
        except ValueError:
            messagebox.showerror(APP_NAME, "Enter a delay from 0 to 60 seconds.", parent=self.root)
            return
        if not 0 <= delay <= 60:
            messagebox.showerror(APP_NAME, "Enter a delay from 0 to 60 seconds.", parent=self.root)
            return

        command_path = shutil.which("xfce4-screenshooter")
        if not command_path:
            messagebox.showerror(
                APP_NAME,
                "The screenshot capture tool is not available on this system.",
                parent=self.root,
            )
            return

        output_path: Path | None = None
        if self.output.get() == "save":
            pictures = Path.home() / "Pictures"
            initial_dir = pictures if pictures.is_dir() else Path.home()
            filename = f"Screenshot-{datetime.now():%Y-%m-%d_%H-%M-%S}.png"
            selected_path = filedialog.asksaveasfilename(
                parent=self.root,
                title="Save screenshot",
                initialdir=str(initial_dir),
                initialfile=filename,
                defaultextension=".png",
                filetypes=(("PNG image", "*.png"),),
            )
            if not selected_path:
                return
            output_path = Path(selected_path)

        mode_option = {
            "fullscreen": "--fullscreen",
            "window": "--window",
            "region": "--region",
        }[self.mode.get()]
        command = [command_path, mode_option, "--delay", str(delay)]
        if output_path is not None:
            command.extend(("--save", str(output_path)))
        else:
            command.append("--clipboard")

        self.capture_button.configure(state="disabled")
        self.status.configure(text="Preparing screenshot…")
        self.root.withdraw()
        self.root.after(
            150,
            lambda: threading.Thread(
                target=self._run_capture,
                args=(command, output_path),
                daemon=True,
            ).start(),
        )

    def _run_capture(self, command: list[str], output_path: Path | None) -> None:
        try:
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.results.put((result.returncode, result.stderr.strip(), str(output_path) if output_path else None))
        except OSError as error:
            self.results.put((-1, str(error), str(output_path) if output_path else None))

    def _drain_results(self) -> None:
        try:
            return_code, error_text, output_path = self.results.get_nowait()
        except queue.Empty:
            self.root.after(100, self._drain_results)
            return

        self.root.deiconify()
        self.capture_button.configure(state="normal")
        if return_code != 0:
            detail = error_text or f"The capture tool exited with code {return_code}."
            self.status.configure(text="Screenshot was not captured.")
            messagebox.showerror(APP_NAME, f"Could not take the screenshot.\n\n{detail}", parent=self.root)
        elif output_path and not Path(output_path).is_file():
            self.status.configure(text="No screenshot was saved.")
            messagebox.showinfo(
                APP_NAME,
                "No screenshot was saved. The capture may have been cancelled.",
                parent=self.root,
            )
        elif output_path:
            self.status.configure(text=f"Saved: {output_path}")
        else:
            self.status.configure(text="Screenshot copied to the clipboard.")

        self.root.after(100, self._drain_results)


def main() -> None:
    root = tk.Tk()
    ScreenshotTool(root)
    root.mainloop()


if __name__ == "__main__":
    main()
