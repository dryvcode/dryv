#!/usr/bin/env python3
"""Reject Python imports that climb to a parent package."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Violation:
    file: str
    line: int
    column: int
    module: str


def check() -> list[Violation]:
    files = (
        subprocess.check_output(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT
        )
        .decode()
        .split("\0")
    )
    problems: list[Violation] = []
    for name in dict.fromkeys(files):
        path = ROOT / name
        if path.suffix != ".py" or not path.is_file():
            continue
        try:
            tree = ast.parse(path.read_text(), filename=name)
        except SyntaxError:
            # Syntax errors belong to the package's normal typecheck.
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 1:
                problems.append(
                    Violation(
                        name,
                        node.lineno,
                        node.col_offset + 1,
                        "." * node.level + (node.module or ""),
                    )
                )
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "import_module"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value.startswith("..")
            ):
                problems.append(
                    Violation(
                        name, node.lineno, node.col_offset + 1, node.args[0].value
                    )
                )
    return problems


def main() -> int:
    violations = check()
    if "--json" in sys.argv:
        print(json.dumps([asdict(item) for item in violations]))
    else:
        for item in violations:
            print(
                f"{item.file}:{item.line}:{item.column}: parent-relative import {item.module!r}. Use a package-qualified import."
            )
        print(f"Python imports checked, {len(violations)} violation(s).")
    return int(bool(violations))


if __name__ == "__main__":
    raise SystemExit(main())
