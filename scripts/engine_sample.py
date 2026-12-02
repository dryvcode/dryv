#!/usr/bin/env python3
"""Send a Dryv project directory to a running Engine API and print the validation and plan results.

Usage: python3 scripts/engine_sample.py <project-dir> [--url URL] [--raw]

Needs no CLI and no dependencies beyond the Python standard library. Start the Engine first with
`bun run dev` (it listens on http://127.0.0.1:8750 unless DRYV_ENGINE_PORT is set). Files are sent as
the request's in-memory workspace, so nothing is read from or written to the Engine's disk.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

SKIP_DIRS = {".git", ".dryv", "node_modules", "generated", "__pycache__"}


def workspace_files(root: Path) -> list[dict[str, str]]:
    files: list[dict[str, str]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or SKIP_DIRS.intersection(relative.parts):
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary files are not needed for validation or planning
        files.append({"kind": "text", "path": relative.as_posix(), "content": content})
    return files


def call(url: str, operation: str, root: Path) -> dict[str, object]:
    body = {
        "contract_version": "dryv.engine/v1alpha1",
        "operation": operation,
        "request_id": f"sample-{operation}-{uuid.uuid4().hex[:8]}",
        "project": {"entrypoint": "dryv.yaml", "workspace": {"files": workspace_files(root)}},
    }
    request = urllib.request.Request(
        f"{url}/v1/{operation}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            result: dict[str, object] = json.load(response)
            return result
    except urllib.error.HTTPError as error:
        sys.exit(f"{operation}: HTTP {error.code}: {error.read().decode(errors='replace')}")
    except urllib.error.URLError as error:
        sys.exit(f"cannot reach the Engine at {url} ({error.reason}). Start it with `bun run dev`.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("project", type=Path, help="directory that contains dryv.yaml")
    port = os.environ.get("DRYV_ENGINE_PORT", "8750")
    parser.add_argument("--url", default=f"http://127.0.0.1:{port}")
    parser.add_argument("--raw", action="store_true", help="print the raw JSON replies")
    args = parser.parse_args()
    if not (args.project / "dryv.yaml").is_file():
        sys.exit(f"{args.project} has no dryv.yaml")

    validated = call(args.url, "validate", args.project)
    if args.raw:
        print(json.dumps(validated, indent=2))
    diagnostics = validated.get("diagnostics")
    print(f"validate: valid={validated.get('valid')} diagnostics={len(diagnostics) if isinstance(diagnostics, list) else 0}")
    if validated.get("valid") is not True:
        print(json.dumps(diagnostics, indent=2))
        return 1

    planned = call(args.url, "plan", args.project)
    if args.raw:
        print(json.dumps(planned, indent=2))
    artifacts = planned.get("artifacts")
    paths = [a.get("path") for a in artifacts if isinstance(a, dict)] if isinstance(artifacts, list) else []
    print(f"plan: success={planned.get('success')} artifacts={len(paths)}")
    for path in paths:
        print(f"  {path}")
    if planned.get("success") is not True:
        print(json.dumps(planned.get("diagnostics"), indent=2))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
