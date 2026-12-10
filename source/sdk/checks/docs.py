"""Validate Dryv docs: relative links and referenced repository paths.

Usage: python3 source/sdk/checks/docs.py

Stdlib only so it runs anywhere without installing dependencies.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOCS = REPO / "docs"

REPO_ROOTS = ("source", "scripts", "examples", "docs", "assets", "deploy")
# Historical Platform references describe code maintained outside this repository.
PLATFORM_PATH = "source/apps"
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
PATH_RE = re.compile(rf"`((?:{'|'.join(REPO_ROOTS)})/[A-Za-z0-9_./-]+)`")
FENCE_RE = re.compile(r"^```.*?^```", re.DOTALL | re.MULTILINE)


@dataclass(frozen=True)
class Problem:
    file: Path
    message: str

    def __str__(self) -> str:
        return f"{self.file.relative_to(REPO)}: {self.message}"


def doc_files() -> list[Path]:
    return sorted(
        path
        for path in DOCS.rglob("*.md")
        if not any(
            part.startswith((".", "_")) for part in path.relative_to(DOCS).parts[:-1]
        )
    )


def check_links(path: Path, text: str) -> list[Problem]:
    problems = []
    prose = FENCE_RE.sub("", text)
    for target in LINK_RE.findall(prose):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        resolved = (path.parent / target.split("#", 1)[0]).resolve()
        if not resolved.exists():
            problems.append(Problem(path, f"broken link: {target}"))
    for ref in PATH_RE.findall(prose):
        if ref == PLATFORM_PATH or ref.startswith(PLATFORM_PATH + "/"):
            continue
        if not (REPO / ref.rstrip("/")).exists():
            problems.append(Problem(path, f"referenced path does not exist: {ref}"))
    return problems


def main() -> int:
    problems: list[Problem] = []
    files = doc_files()
    for path in files:
        text = path.read_text(encoding="utf-8")
        problems += check_links(path, text)
    for problem in problems:
        print(problem)
    print(f"checked {len(files)} docs, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
