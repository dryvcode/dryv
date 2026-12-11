"""Real compiler execution shared by independent consumer parity scenarios."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager

ROOT = Path(__file__).resolve().parents[2]
REPO = next(parent for parent in ROOT.parents if (parent / "source/engine").is_dir())


def capture() -> DryvIR:
    captured = capture_author_entrypoint(str(ROOT / "author.py"), python_executable=sys.executable)
    return compile_ir(captured.state)


def typescript_ir(fixture: str) -> DryvIR:
    compiler = REPO / "source/plugins/authoring/typescript/compiler/bin/dryv-ts.ts"
    session = "python-design-parity"
    request = {
        "type": "compile-request",
        "session_id": session,
        "entrypoint": str(
            Path(fixture)
            if Path(fixture).is_absolute()
            else compiler.parent.parent / f"tests/fixtures/{fixture}"
        ),
        "protocol_versions": ["dryv.authoring/v1alpha1"],
        "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        "batch_size": 64,
    }
    completed = subprocess.run(
        ["bun", str(compiler), "stdio"],
        cwd=compiler.parent.parent,
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    manager = AuthoringIngestionManager()
    for frame in completed.stdout.splitlines():
        if frame.strip():
            manager.ingest_frame(session, "build", frame)
    typescript = manager.finalize(session, "build").document
    return typescript


def typescript_example(tmp_path: Path, name: str) -> DryvIR:

    (tmp_path / "package.json").write_text(
        json.dumps({"name": "completion-parity", "type": "module"})
    )
    package = tmp_path / "node_modules/@dryvcode"
    package.mkdir(parents=True)
    (package / "author").symlink_to(
        REPO / "source/plugins/authoring/typescript/author", target_is_directory=True
    )
    entry = tmp_path / f"{name}.ts"
    entry.write_bytes((ROOT / "fixtures" / f"{name}.ts").read_bytes())
    checked = subprocess.run(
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
            str(entry),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    return typescript_ir(str(entry))
