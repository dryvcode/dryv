"""Selective typed field-query filters cover the canonical vocabulary without wildcard expansion."""

import sys
from enum import Enum
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.query import filter
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_enum_fields_can_select_equal_and_in_without_enabling_every_filter() -> None:
    class Status(Enum):
        ACTIVE = "active"
        CLOSED = "closed"

    domain = dryv.Group("selective_filters")
    State = domain.property("State", dryv.Property.enum(Status))

    @domain.schema("Item")
    class Item(dryv.Schema):
        state = dryv.Field(State).query(filter=(filter.EQUAL, filter.IN))

    ir = compile_ir(dryv.App("selective_filters").groups(domain).snapshot())
    query = ir.schemas["selective_filters.Item"].fields["state"].query
    assert query is not None
    assert query.filter == ["equal", "in"]


def test_all_field_query_operator_values_match_independent_typescript(tmp_path: Path) -> None:
    from capability_examples.fieldfilters import app

    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "fieldfilters")
    )
    selected = {
        operator
        for field in actual.schemas["fieldfilters.Selection"].fields.values()
        if field.query is not None
        for operator in field.query.filter or ()
    }
    assert selected == {operator.value for operator in dryv.Filter}
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_selective_field_query_contracts_compile_through_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "fieldfilters_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


@pytest.mark.parametrize("variant", ["ordinary-text-date-filter", "unordered-enum"])
def test_canonical_property_eligibility_is_still_checked_after_python_value_typing(
    variant: str,
) -> None:
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    domain = dryv.Group("filter_eligibility")

    class Status(Enum):
        OPEN = "open"

    Value = (
        domain.property("Value", dryv.Property.string())
        if variant == "ordinary-text-date-filter"
        else domain.property("Value", dryv.Property.enum(Status))
    )

    @domain.schema("Item")
    class Item(dryv.Schema):
        value = dryv.Field(Value).query(filter=(filter.BEFORE,))

    with pytest.raises(AuthoringValidationError, match="query operator before is not supported"):
        compile_ir(dryv.App("filter_eligibility").groups(domain).snapshot())
