#!/usr/bin/env python3
"""Run the example's runtime, compiler parity, and positive/negative typing proofs."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import TypedDict, cast

ROOT = Path(__file__).resolve().parent
REPO = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
)
PYRIGHT = REPO / "node_modules/.bin/pyright"


class Position(TypedDict):
    line: int


class DiagnosticRange(TypedDict):
    start: Position


class Diagnostic(TypedDict):
    file: str
    severity: str
    range: DiagnosticRange
    message: str


class PyrightReport(TypedDict):
    generalDiagnostics: list[Diagnostic]


def run(command: list[str], *, succeeds: bool = True) -> str:
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=180)
    output = result.stdout + result.stderr
    if succeeds != (result.returncode == 0):
        print(output)
        raise SystemExit(f"Unexpected result ({result.returncode}): {' '.join(command)}")
    return output


def check_negative_typing() -> None:
    fixture = ROOT / "tests/typing_invalid.py"
    expected = {
        index
        for index, line in enumerate(fixture.read_text().splitlines(), 1)
        if "# EXPECT_ERROR:" in line
    }
    mypy = run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            "pyproject.toml",
            "--no-pretty",
            "--no-error-summary",
            "tests/typing_invalid.py",
        ],
        succeeds=False,
    )
    mypy_lines = {int(line) for line in re.findall(r"tests/typing_invalid.py:(\d+): error:", mypy)}
    if mypy_lines != expected:
        raise SystemExit(
            f"mypy diagnostic lines differ: expected {expected}, got {mypy_lines}\n{mypy}"
        )
    raw = run(
        [
            str(PYRIGHT),
            "--pythonpath",
            sys.executable,
            "--project",
            "pyproject.toml",
            "--outputjson",
            "tests/typing_invalid.py",
        ],
        succeeds=False,
    )
    report = cast(PyrightReport, json.loads(raw))
    errors = [item for item in report["generalDiagnostics"] if item["severity"] == "error"]
    if any(Path(item["file"]).resolve() != fixture for item in errors):
        raise SystemExit(f"Unexpected Pyright diagnostic outside negative fixture:\n{raw}")
    pyright_lines = {item["range"]["start"]["line"] + 1 for item in errors}
    if pyright_lines != expected:
        raise SystemExit(
            f"Pyright diagnostic lines differ: expected {expected}, got {pyright_lines}\n{raw}"
        )
    print(f"Both checkers rejected all {len(expected)} deliberately invalid lines.")


def main() -> None:
    if "--ir" in sys.argv:
        from dryv.compiler.modules.execution.project import capture_author_entrypoint
        from dryv.compiler.modules.lowering import compile_ir

        captured = capture_author_entrypoint(
            str(ROOT / "author.py"), python_executable=sys.executable
        )
        print(
            compile_ir(captured.state).model_dump_json(by_alias=True, exclude_none=True, indent=2)
        )
        return
    if "--runtime-only" in sys.argv:
        print(run([sys.executable, "-m", "pytest", "-q"]), end="")
        return
    print(run([sys.executable, "-m", "ruff", "check", "."]), end="")
    print(run([sys.executable, "-m", "ruff", "format", "--check", "."]), end="")
    print(run([sys.executable, "-m", "mypy", "--config-file", "pyproject.toml"]), end="")
    print(
        run([str(PYRIGHT), "--pythonpath", sys.executable, "--project", "pyproject.toml"]), end=""
    )
    print(
        run(
            [
                "bun",
                str(REPO / "node_modules/typescript/bin/tsc"),
                "--ignoreConfig",
                "--noEmit",
                "--module",
                "esnext",
                "--moduleResolution",
                "bundler",
                "--target",
                "es2022",
                "--strict",
                "--types",
                "bun,node",
                "--typeRoots",
                str(REPO / "source/plugins/authoring/typescript/compiler/node_modules/@types"),
                "--esModuleInterop",
                "discover_typescript.ts",
            ]
        ),
        end="",
    )
    check_negative_typing()
    if "--typing-only" not in sys.argv:
        print(run([sys.executable, "-m", "pytest", "-q"]), end="")


if __name__ == "__main__":
    main()
