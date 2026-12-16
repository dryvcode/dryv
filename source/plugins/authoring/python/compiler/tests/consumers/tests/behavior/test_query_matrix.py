"""Canonical read operators, nullable operands and enum literals retain declared types."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.contracts import QueryComparisonState
from dryv.author.modules.persistence.queries import QueryRow
from dryv.author.modules.persistence.query import QueryScope, Row
from dryv.author.modules.schema.fields import schema_ref
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryAllOf,
    QueryAnyOf,
    QueryComparison,
    QueryNot,
)
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_read_query_enum_literals_lower_to_the_existing_scalar_constant() -> None:
    from capability_examples.querymatrix import Item, Status

    row = Row(Item, QueryRow(schema_ref(Item)), QueryScope(None))
    predicate = row.field(Item.state).literal(Status.OPEN)
    assert isinstance(predicate.state, QueryComparisonState)
    assert predicate.state.constant == "open"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_query_literal_numbers_must_be_finite(value: float) -> None:
    domain = dryv.Group("query_finite")
    Number = domain.property("Number", dryv.Property.number.double())

    @domain.schema("Item")
    class Item(dryv.Schema):
        value = dryv.Field(Number)

    row = Row(Item, QueryRow(schema_ref(Item)), QueryScope(None))
    with pytest.raises(dryv.AuthoringError, match="finite"):
        row.field(Item.value).literal(value)


def test_query_operator_nullable_enum_and_unique_cardinality_meaning_matches_typescript(
    tmp_path: Path,
) -> None:
    from capability_examples.querymatrix import app

    actual = compile_ir(app.snapshot())
    expected = typescript_example(tmp_path, "querymatrix")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_query_matrix_compiles_through_the_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "querymatrix_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_zero_or_one_cannot_rely_on_an_optional_identity_filter() -> None:
    from capability_examples.querymatrix import app

    ir = compile_ir(app.snapshot()).model_copy(deep=True)
    query = ir.queries["querymatrix.ById"]
    assert isinstance(query, Query)
    query.parameters["id"] = query.parameters["id"].model_copy(update={"optional": True})
    validation = validate_runtime_ir(ir)
    assert not validation.valid
    assert any(
        item.code == "ir.query.invalid" and "zero-or-one" in item.message
        for item in validation.diagnostics
    )


def test_starts_with_requires_a_string_property_even_when_python_value_types_match() -> None:
    from capability_examples.querymatrix import app

    ir = compile_ir(app.snapshot()).model_copy(deep=True)
    query = ir.queries["querymatrix.Compared"]
    assert isinstance(query, Query)
    predicate = query.where[6]
    assert isinstance(predicate, QueryComparison)
    query.where[6] = predicate.model_copy(update={"operator": "starts-with"})
    validation = validate_runtime_ir(ir)
    assert not validation.valid
    assert any(
        item.code == "ir.query.invalid" and "starts-with requires a string property" in item.message
        for item in validation.diagnostics
    )


def test_temporal_literals_retain_the_current_engine_restriction() -> None:
    from capability_examples.querymatrix import app

    ir = compile_ir(app.snapshot()).model_copy(deep=True)
    query = ir.queries["querymatrix.Compared"]
    assert isinstance(query, Query)
    predicate = query.where[6]
    assert isinstance(predicate, QueryComparison)
    query.where[6] = predicate.model_copy(update={"parameter": None, "constant": "2026-01-01"})
    validation = validate_runtime_ir(ir)
    assert not validation.valid
    assert any(
        item.code == "ir.query.invalid"
        and "constant '2026-01-01' is not a value of the column's property" in item.message
        for item in validation.diagnostics
    )


def test_nested_conditions_and_text_operators_lower_to_a_condition_tree() -> None:
    from capability_examples.querymatrix import app

    ir = compile_ir(app.snapshot())
    assert validate_runtime_ir(ir).valid
    query = ir.queries["querymatrix.Conditioned"]
    assert isinstance(query, Query)
    [root] = query.where
    assert isinstance(root, QueryAnyOf)
    first, second = root.items
    assert isinstance(first, QueryAllOf)
    assert [item.operator for item in first.items if isinstance(item, QueryComparison)] == [
        "contains",
        "ends-with",
    ]
    assert isinstance(second, QueryNot)
    assert isinstance(second.item, QueryComparison) and second.item.operator == "not-equal"
