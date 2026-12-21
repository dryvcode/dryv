"""Builder projections remain schema references in whole-value transaction bindings."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from capability_examples.projectionflow import app
from tests.support.compilation import typescript_example


def test_builder_projection_transaction_whole_values_match_typescript(tmp_path: Path) -> None:
    actual = compile_ir(app.snapshot())
    assert validate_runtime_ir(actual).valid
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "projectionflow")
    )
    entry = Path(__file__).resolve().parents[2] / "projectionflow_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(captured.state))


def test_whole_projection_values_check_identity_and_failed_capture_recovery() -> None:
    domain = dryv.Group("projectionidentity")
    text = domain.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    selected = domain.projection(
        "Selected", dryv.Projection(Item).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Item.name)
    )
    other = domain.projection(
        "Other", dryv.Projection(Item).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Item.name)
    )
    echo = domain.operation(
        "Echo",
        dryv.Operation(input=selected, output=selected).effects(
            reads=True, transaction=dryv.Participation.PARTICIPANT
        ),
    )
    wrong = True

    def forward(tx: dryv.Transaction[dryv.Schema]) -> dryv.Result[dryv.Schema]:
        return dryv.result(other if wrong else selected, tx.call("echo", echo, tx.input))

    domain.transaction("Forward", input=selected, output=selected, steps=forward)
    local = (
        dryv.App("projectionidentity")
        .groups(domain)
        .stores(Database)
        .provides(echo)
        .access(StoreAccess(read=True))
    )
    with pytest.raises(dryv.AuthoringError, match="result schema"):
        local.snapshot()
    wrong = False
    assert validate_runtime_ir(compile_ir(local.snapshot())).valid


def test_projection_values_reject_mixed_bindings_foreign_scopes_and_inferred_fields() -> None:
    from dryv.author.modules.persistence.transaction import Transaction
    from dryv.author.modules.persistence.transaction_values import Scope
    from dryv.author.modules.persistence.transactions import TransactionBuilder

    from capability_examples.projectionflow import Item, echo, selected

    left: Transaction[dryv.Schema] = Transaction(TransactionBuilder(), selected, Scope())
    right: Transaction[dryv.Schema] = Transaction(TransactionBuilder(), selected, Scope())
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        left.call("foreign", echo, right.input)
    with pytest.raises(dryv.AuthoringError, match="whole value or field bindings"):
        left.call("mixed", echo, left.input, right.input)
    with pytest.raises(dryv.AuthoringError, match="not inferred fields"):
        left.input.field(Item.name)

    plain: Transaction[dryv.Schema] = Transaction(TransactionBuilder(), Item, left.scope)
    with pytest.raises(dryv.AuthoringError, match="different schema"):
        left.call("different", echo, plain.input)
    left.scope.active = False
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        left.call("closed", echo, left.input)
