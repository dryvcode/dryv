from __future__ import annotations

import yaml

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.paths import EXAMPLES_ROOT

_EXAMPLE = EXAMPLES_ROOT / "ir" / "dryv.ir.yaml"


def test_flagship_ir_example_matches_current_runtime_ir() -> None:
    payload: object = yaml.safe_load(_EXAMPLE.read_text(encoding="utf-8"))
    ir = DryvIR.model_validate(payload)
    result = validate_runtime_ir(ir)

    assert result.valid, "\n".join(
        f"{diagnostic.path}: {diagnostic.code}: {diagnostic.message}"
        for diagnostic in result.diagnostics
    )
