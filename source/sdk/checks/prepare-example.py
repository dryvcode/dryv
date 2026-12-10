"""Prepare a portable IR-backed example from production Python contracts."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

REPO = Path(__file__).resolve().parents[3]


def prepare(source: Path, target: Path) -> None:
    if target.exists():
        raise ValueError(
            "Choose an unused target; existing directories are never replaced"
        )
    # Finish capture and parity checks before creating any output directory.
    documents: dict[str, DryvIR] = {}
    for name, entrypoint in [
        ("main", "author.py"),
        ("reporting", "reporting_author.py"),
    ]:
        entry = source / "contracts" / entrypoint
        if not entry.is_file():
            continue
        first = compile_ir(
            capture_author_entrypoint(
                str(entry), python_executable=sys.executable
            ).state
        )
        second = compile_ir(
            capture_author_entrypoint(
                str(entry), python_executable=sys.executable
            ).state
        )
        assert semantic_ir_digest(first) == semantic_ir_digest(second), (
            "Nondeterministic capture"
        )
        ts_entry = (
            source / "contracts" / ("main.ts" if name == "main" else "reporting.ts")
        )
        if ts_entry.exists():
            session = f"curated-{name}"
            request = {
                "type": "compile-request",
                "session_id": session,
                "entrypoint": str(ts_entry),
                "protocol_versions": ["dryv.authoring/v1alpha1"],
                "runtime_ir_versions": ["dryv.ir/v1alpha1"],
                "batch_size": 64,
            }
            process = subprocess.run(
                [
                    "bun",
                    str(
                        REPO
                        / "source/plugins/authoring/typescript/compiler/bin/dryv-ts.ts"
                    ),
                    "stdio",
                ],
                input=json.dumps(request) + "\n",
                capture_output=True,
                text=True,
                check=True,
            )
            manager = AuthoringIngestionManager()
            for line in process.stdout.splitlines():
                if line.strip():
                    manager.ingest_frame(session, "build", line)
            equivalent = manager.finalize(session, "build").document
            assert semantic_ir_digest(first) == semantic_ir_digest(equivalent), (
                f"{name}: Python/TypeScript differ"
            )
        documents[name] = first
    target.mkdir(parents=True)
    config = (source / "dryv.yaml").read_text()
    for name, document in documents.items():
        entry = "author.py" if name == "main" else "reporting_author.py"
        config = config.replace(
            f"{{ type: python, path: contracts, entrypoint: {entry} }}",
            f"{{ type: ir, path: {name}.ir.yaml }}",
        )
        (target / f"{name}.ir.yaml").write_text(
            document.model_dump_json(by_alias=True, exclude_none=True, indent=2) + "\n"
        )
    (target / "dryv.yaml").write_text(config)
    for pack in (REPO / "examples/packs").iterdir():
        if pack.is_dir():
            shutil.copytree(
                pack,
                target / "packs" / pack.name,
                ignore=shutil.ignore_patterns(
                    "tests", "node_modules", ".venv", "__pycache__"
                ),
            )
    print(
        f"Prepared {source.name}: repeat compilation and language parity passed; {target}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    arguments = parser.parse_args()
    prepare(arguments.source.resolve(), arguments.target.resolve())
