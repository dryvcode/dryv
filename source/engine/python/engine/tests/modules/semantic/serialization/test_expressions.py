from __future__ import annotations

import json

from dryv.engine.contracts.semantic import (
    DryvIR,
    Expression,
    ExpressionValue,
    Group,
    GroupRef,
    Info,
)
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.serialization import serialize_ir_jsonl


def test_expression_registry_round_trips_through_jsonl() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="expressions",
        info=Info(title="Expressions", version="1"),
        groups={"shared": Group()},
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"),
                value=ExpressionValue.model_validate({"function": "now"}),
            )
        },
    )
    serialized = serialize_ir_jsonl(ir)
    records = [json.loads(line) for line in serialized.splitlines()]
    expression = next(record for record in records if record["kind"] == "expression")
    assert expression == {
        "kind": "expression",
        "name": "shared.CurrentTime",
        "value": {"group": {"$ref": "#/groups/shared"}, "value": {"function": "now"}},
    }
    loaded = loads(serialized, format=DocumentFormat.JSONL)
    assert loaded == ir
