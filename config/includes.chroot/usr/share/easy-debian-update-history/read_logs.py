#!/usr/bin/env python3
"""Read fixed APT history log paths for the update-history viewer."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path


APT_HISTORY = Path("/var/log/apt")


def main() -> None:
    logs: list[str] = []
    had_read_error = False
    try:
        paths = list(APT_HISTORY.glob("history.log*"))
    except OSError:
        paths = []
        had_read_error = True

    for path in paths:
        try:
            opener = gzip.open if path.name.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as history_file:
                logs.append(history_file.read())
        except (OSError, EOFError):
            had_read_error = True

    json.dump({"logs": logs, "had_read_error": had_read_error}, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
