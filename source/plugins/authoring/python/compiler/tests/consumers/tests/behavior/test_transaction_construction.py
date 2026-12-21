"""Explicit literal/object bindings lower to existing transaction value kinds."""

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope
from dryv.author.modules.persistence.transactions import TransactionBuilder


def test_transaction_literals_and_objects_are_owned_values_without_record_execution() -> None:
    domain = dryv.Group("construction")
    Text = domain.property("Text", dryv.Property.string())

    class Address(dryv.Composite):
        city = dryv.Field(Text)

    AddressValue = domain.property("Address", dryv.Property.composite(Address))

    @domain.schema("Request")
    class Request(dryv.Schema):
        address = dryv.Field(AddressValue)

    tx = Transaction(TransactionBuilder(), Request, Scope())
    city = tx.literal("Nairobi")
    address = tx.object(Address, dryv.bind(Address.city, city))
    assert address.scope is tx.scope
    assert not hasattr(address, "field")


def test_construction_compiles_in_the_project_interpreter_with_engine_validation() -> None:
    import sys

    from dryv.compiler.modules.execution.project import capture_author_entrypoint
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    entry = Path(__file__).resolve().parents[2] / "construction_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_transaction_construction_matches_independent_native_python() -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    from capability_examples.construction import app
    from tests.construction_reference import reference

    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(reference()))
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert set(actual.schemas) == {"construction.Request", "construction.Result"}


def test_shared_construction_meaning_matches_typescript_without_the_record_literal(
    tmp_path: Path,
) -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    from capability_examples.construction import app
    from tests.support.compilation import typescript_example

    common = compile_ir(app.snapshot()).model_copy(deep=True)
    # Official TS treats a record JSON literal as a schema-object binding (separate reproduction below).
    # Compare exactly the shared subset, while full native-Python equality above retains record coverage.
    del common.properties.records["construction.Scores"]
    del common.schemas["construction.Result"].fields["scores"]
    order = common.schemas["construction.Result"].field_order
    assert order is not None
    order.remove("scores")
    query = common.queries["construction.Build"]
    assert isinstance(query, TransactionQuery)
    del query.steps[0].input.fields["scores"]
    assert semantic_ir_digest(common) == semantic_ir_digest(
        typescript_example(tmp_path, "construction")
    )


def test_official_typescript_record_literal_limitation_is_reproduced(tmp_path: Path) -> None:
    from dryv.engine.modules.authoring.ingestion_error import AuthoringIngestionError

    from tests.support.compilation import typescript_example

    with pytest.raises(
        AuthoringIngestionError, match="value binding path does not traverse a named object"
    ):
        typescript_example(tmp_path, "construction-record-limitation")


def test_construction_checks_ownership_completeness_duplicates_and_scope() -> None:
    from capability_examples.construction import Profile, Request, Result

    tx = Transaction(TransactionBuilder(), Request, Scope())
    with pytest.raises(dryv.AuthoringError, match="Missing bindings"):
        tx.object(Profile)
    with pytest.raises(dryv.AuthoringError, match="different schema"):
        tx.object(Profile, dryv.bind(Result.note, tx.literal(None)))
    with pytest.raises(dryv.AuthoringError, match="Duplicate binding"):
        tx.object(
            Profile,
            dryv.bind(Profile.city, tx.literal("one")),
            dryv.bind(Profile.city, tx.literal("two")),
        )
    foreign = Transaction(TransactionBuilder(), Request, Scope())
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        tx.object(
            Profile,
            dryv.bind(Profile.city, foreign.literal("city")),
            dryv.bind(Profile.active, tx.literal(True)),
        )
    tx.scope.active = False
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        tx.literal("late")
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        tx.object(Profile)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {"nested": [float("inf")]}])
def test_invalid_literal_values_do_not_poison_later_values(value: object) -> None:
    from capability_examples.construction import Request

    tx = Transaction(TransactionBuilder(), Request, Scope())
    with pytest.raises(dryv.AuthoringError, match="finite"):
        tx.literal(value)
    assert tx.literal("valid").scope is tx.scope


def test_object_bindings_can_be_returned_whole_without_fabricated_fields() -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    domain = dryv.Group("whole_construction")
    Text = domain.property("Text", dryv.Property.string())

    @domain.schema("Input")
    class Input(dryv.Schema):
        value = dryv.Field(Text)

    class Database(dryv.Stores):
        main = dryv.Store("main")

    echo = domain.operation(
        "Echo",
        dryv.Operation(input=Input, output=Input).effects(
            reads=True, transaction=dryv.Participation.PARTICIPANT
        ),
    )

    def steps(tx: dryv.Transaction[Input]) -> dryv.Result[Input]:
        tx.call("echo", echo, tx.input)
        return dryv.result(Input, tx.object(Input, dryv.bind(Input.value, tx.literal("constant"))))

    domain.transaction("Whole", input=Input, output=Input, steps=steps)
    app = (
        dryv.App("whole_construction")
        .groups(domain)
        .stores(Database)
        .provides(echo)
        .access(StoreAccess(read=True))
    )
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid
