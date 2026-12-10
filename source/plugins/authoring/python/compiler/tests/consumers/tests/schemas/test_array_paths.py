"""Array navigation requires an existing canonical minimum, never an assumed element."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope
from dryv.author.modules.persistence.transactions import TransactionBuilder
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_named_array_elements_preserve_shape_and_reject_unguaranteed_indexes() -> None:
    domain = dryv.Group("arraypaths")
    Text = domain.property("Text", dryv.Property.string())

    @domain.schema("Item")
    class Item(dryv.Schema):
        title = dryv.Field(Text)

    @domain.schema("Request")
    class Request(dryv.Schema):
        items = dryv.Field(Item).array(min=2)
        titles = dryv.Field(Text).array(min=1)
        unknown = dryv.Field(Item).array()
        omitted = dryv.Field(Item).array(min=1).optional()

    class Inputs(dryv.Ports):
        request = dryv.Port(Request)

    tx = Transaction(TransactionBuilder(), Request, Scope())
    value = tx.input.field(Request.items).item(1)
    assert isinstance(value, dryv.ObjectValue)
    value.field(Item.title)
    flow = dryv.Workflow(inputs=Inputs).input(Inputs.request)
    flow.field(Request.items).item(1).field(Item.title)
    for index in (-1, 2, True):
        with pytest.raises(dryv.AuthoringError, match="guaranteed"):
            tx.input.field(Request.items).item(index)
        with pytest.raises(dryv.AuthoringError, match="guaranteed"):
            flow.field(Request.items).item(index)
    with pytest.raises(dryv.AuthoringError, match="guaranteed"):
        tx.input.field(Request.unknown).item(0)
    with pytest.raises(dryv.AuthoringError, match="guaranteed"):
        flow.field(Request.omitted).item(0)
    with pytest.raises(dryv.AuthoringError, match="guaranteed"):
        tx.input.field(Request.omitted).item(0)
    tx.scope.active = False
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        value.field(Item.title)


def test_guaranteed_array_paths_match_independent_typescript(tmp_path: Path) -> None:
    from capability_examples.arraypaths import app

    expected = typescript_example(tmp_path, "arraypaths")
    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_guaranteed_array_paths_compile_through_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "arraypaths_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_engine_independently_rejects_array_indexes_above_canonical_minimum() -> None:
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery

    from capability_examples.arraypaths import app

    actual = compile_ir(app.snapshot()).model_copy(deep=True)
    query = actual.queries["arraypaths.Second"]
    assert isinstance(query, TransactionQuery)
    query.steps[0].input.fields["title"].path[1] = "2"
    validation = validate_runtime_ir(actual)
    assert not validation.valid
    assert any(
        item.code == "ir.query.invalid"
        and "array binding index must be guaranteed by canonical minimum length" in item.message
        for item in validation.diagnostics
    )
