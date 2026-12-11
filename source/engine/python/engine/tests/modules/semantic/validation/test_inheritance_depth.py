"""Inheritance graph limits must run before recursive semantic processing."""

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.schemas import Schema
from dryv.engine.contracts.semantic.foundation.refs import GroupRef, SchemaRef
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def chain(length: int, *, reverse: bool = False) -> DryvIR:
    schemas = {
        f"core.Level{index:04}": Schema(
            group=GroupRef(ref="#/groups/core"),
            abstract=True,
            extends=None if index == 0 else SchemaRef(ref=f"#/schemas/core.Level{index - 1:04}"),
        )
        for index in range(length)
    }
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "depth",
            "info": {"title": "Depth", "version": "1"},
            "groups": {"core": {}},
        }
    )
    return ir.model_copy(
        update={"schemas": dict(reversed(list(schemas.items()))) if reverse else schemas}
    )


def test_sixty_four_authored_levels_are_valid() -> None:
    result = validate_runtime_ir(chain(64))
    assert result.valid, result.diagnostics


@pytest.mark.parametrize("length", [65, 1500])
def test_excessive_depth_is_a_diagnostic_not_a_recursion_error(length: int) -> None:
    forward = validate_runtime_ir(chain(length))
    backward = validate_runtime_ir(chain(length, reverse=True))
    assert not forward.valid
    assert forward == backward
    assert any(item.code == "ir.schema.inheritance_depth_exceeded" for item in forward.diagnostics)
    assert any("64" in item.message for item in forward.diagnostics)


def test_cycles_and_missing_parents_fail_in_preflight() -> None:
    ir = chain(3)
    ir.schemas["core.Level0000"] = ir.schemas["core.Level0000"].model_copy(
        update={"extends": SchemaRef(ref="#/schemas/core.Level0002")}
    )
    assert {item.code for item in validate_runtime_ir(ir).diagnostics} == {
        "ir.schema.inheritance_cycle"
    }
    ir.schemas["core.Level0000"] = ir.schemas["core.Level0000"].model_copy(
        update={"extends": SchemaRef(ref="#/schemas/core.Missing")}
    )
    assert {item.code for item in validate_runtime_ir(ir).diagnostics} == {
        "ir.schema.unresolved_parent"
    }
