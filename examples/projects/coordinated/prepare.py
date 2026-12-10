"""Capture authored contracts and copy an isolated, IR-backed generation project."""

import subprocess
import sys
from pathlib import Path

repo = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "source/engine").is_dir()
)
subprocess.run(
    [
        str(repo / "source/plugins/authoring/python/compiler/.venv/bin/python"),
        str(repo / "source/sdk/checks/prepare-example.py"),
        str(Path(__file__).resolve().parent),
        sys.argv[1],
    ],
    check=True,
)
