from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from dryv.author.contracts import AuthorState
from dryv.author.modules.behavior.expressions import expression as expression
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager

from dryv.compiler.modules.lowering import compile_ir

FIXTURES = Path(__file__).parents[1] / "fixtures"

REPOSITORY = Path(__file__).resolve().parents[7]


def _compile_typescript(fixture: str) -> DryvIR:
    if shutil.which("bun") is None:
        pytest.skip("bun is required to compare the TypeScript Author")
    compiler_root = REPOSITORY / "source/plugins/authoring/typescript/compiler"
    compiler = compiler_root / "bin/dryv-ts.ts"
    request = {
        "type": "compile-request",
        "session_id": "scope-parity",
        "entrypoint": f"tests/fixtures/{fixture}.ts",
        "protocol_versions": ["dryv.authoring/v1alpha1"],
        "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        "batch_size": 64,
    }
    completed = subprocess.run(
        ["bun", str(compiler), "stdio"],
        cwd=compiler_root,
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    manager = AuthoringIngestionManager()
    for frame in completed.stdout.splitlines():
        if frame.strip():
            manager.ingest_frame("scope-parity", "build", frame)
    return manager.finalize("scope-parity", "build").document


def _catalog_python() -> DryvIR:
    spec = importlib.util.spec_from_file_location("catalog_app", FIXTURES / "catalog_app.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return compile_ir(module.app.snapshot())


def _cart_app(left_path: str) -> AuthorState:
    commerce = dryv.group("commerce")
    props = commerce.properties({"Count": prop.number.integer()})
    rules = commerce.expressions(
        {
            "QuantityPositive": expression.greater_than(
                expression.context("value", left_path), expression.value(0)
            )
        }
    )
    commerce.schemas(
        {
            "CartItem": schema({"quantity": field(props.Count)}).invariant(
                "quantityPositive", rules.QuantityPositive, message="Quantity must be positive"
            )
        }
    )
    return dryv.app("shop").groups(commerce).snapshot()
