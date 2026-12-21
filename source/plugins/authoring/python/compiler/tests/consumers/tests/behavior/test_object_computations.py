"""Schema-valued computations preserve identity, ownership and canonical value references."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_computation_can_return_a_schema_without_an_extra_property() -> None:
    domain = dryv.Group("object_computation")
    Text = domain.property("Text", dryv.Property.string())

    @domain.schema("Payload")
    class Payload(dryv.Schema):
        title = dryv.Field(Text)

    class Check(dryv.Context):
        request = dryv.slot(Payload)

    identity = domain.computation(
        "Identity",
        contexts=Check,
        output=Payload,
        build=lambda context: context.field(Check.request),
    )

    def steps(tx: dryv.Transaction[Payload]) -> dryv.Result[Payload]:
        value = tx.evaluate("identity", identity, dryv.bind(Check.request, tx.input))
        return dryv.result(Payload, value)

    domain.transaction("IdentityPlan", input=Payload, output=Payload, steps=steps)

    class Database(dryv.Stores):
        main = dryv.Store("main")

    app = (
        dryv.App("object_computation")
        .groups(domain)
        .stores(Database)
        .access(StoreAccess(read=True))
    )
    ir = compile_ir(app.snapshot())
    assert validate_runtime_ir(ir).valid
    assert not ir.properties.records
    assert not ir.properties.composites


def test_schema_computation_output_reachability_is_checked_at_capture() -> None:
    domain = dryv.Group("computation_owner")
    foreign = dryv.Group("computation_foreign")
    Text = foreign.property("Text", dryv.Property.string())

    @foreign.schema("Payload")
    class Payload(dryv.Schema):
        title = dryv.Field(Text)

    class Check(dryv.Context):
        request = dryv.slot(Payload)

    domain.computation(
        "Identity",
        contexts=Check,
        output=Payload,
        build=lambda context: context.field(Check.request),
    )
    app = dryv.App("computation_owner").groups(domain)
    with pytest.raises(dryv.AuthoringError, match="outside the composed graph"):
        app.snapshot()
    app.groups(foreign)
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid


def test_schema_and_projection_computations_match_independent_typescript(tmp_path: Path) -> None:
    from capability_examples.objectcomputation import app

    expected = typescript_example(tmp_path, "objectcomputation")
    actual = compile_ir(app.snapshot())
    assert validate_runtime_ir(actual).valid
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_schema_and_projection_computations_use_the_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "objectcomputation_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_schema_computation_retains_deferred_registration_and_failed_capture_recovery() -> None:
    domain = dryv.Group("deferred_computation")
    Text = domain.property("Text", dryv.Property.string())

    class Payload(dryv.Schema):
        title = dryv.Field(Text)

    class Check(dryv.Context):
        request = dryv.slot(Payload)

    domain.computation(
        "Identity",
        contexts=Check,
        output=Payload,
        build=lambda context: context.field(Check.request),
    )
    app = dryv.App("deferred_computation").groups(domain)
    with pytest.raises(dryv.AuthoringError, match="registered"):
        app.snapshot()
    domain.schema("Payload")(Payload)
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid


def test_object_computations_reject_different_schema_identity_before_registration() -> None:
    from collections.abc import Callable
    from typing import cast

    domain = dryv.Group("computation_identity")
    Text = domain.property("Text", dryv.Property.string())

    @domain.schema("One")
    class One(dryv.Schema):
        title = dryv.Field(Text)

    @domain.schema("Two")
    class Two(dryv.Schema):
        title = dryv.Field(Text)

    class Check(dryv.Context):
        request = dryv.slot(One)

    # An untyped caller cannot bypass nominal class identity with an identical field layout.
    def actual(context: dryv.Environment[Check]) -> dryv.ObjectExpr[One]:
        return context.field(Check.request)

    wrong = cast(
        Callable[[dryv.Environment[Check]], dryv.ObjectExpr[Two]],
        actual,
    )
    with pytest.raises(dryv.AuthoringError, match="different schema"):
        domain.computation("Identity", contexts=Check, output=Two, build=wrong)
    domain.computation(
        "Identity", contexts=Check, output=One, build=lambda context: context.field(Check.request)
    )
    assert validate_runtime_ir(compile_ir(dryv.App("identity").groups(domain).snapshot())).valid


def test_builder_projection_computation_values_remain_opaque() -> None:
    from dryv.author.modules.persistence.transaction import Transaction
    from dryv.author.modules.persistence.transaction_values import Scope
    from dryv.author.modules.persistence.transactions import TransactionBuilder

    from capability_examples.objectcomputation import Item, SelectedContext, SelectedOf

    expression = dryv.Environment(SelectedContext).field(SelectedContext.selected)
    with pytest.raises(dryv.AuthoringError, match="inferred fields"):
        expression.field(Item.title)
    tx = Transaction(TransactionBuilder(), SelectedOf.output, Scope())
    value = tx.evaluate("selected", SelectedOf, dryv.bind(SelectedContext.selected, tx.input))
    with pytest.raises(dryv.AuthoringError, match="inferred fields"):
        value.field(Item.title)


def test_whole_record_stored_read_computations_preserve_the_engine_restriction() -> None:
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    domain = dryv.Group("whole_record_compute")
    Id = domain.property("Id", dryv.Property.string.uuid())

    @domain.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        id = dryv.Field(Id)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items"))

    class Check(dryv.Context):
        record = dryv.slot(Item)

    identity = domain.computation(
        "Identity", contexts=Check, output=Item, build=lambda context: context.field(Check.record)
    )

    @dryv.shape(source=Item)
    class Whole(dryv.Shape):
        item = dryv.computed(identity)

    domain.read("Whole", dryv.Read(Item).most(100).select(Whole))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    app = dryv.App("whole_record_compute").groups(domain).stores(Database)
    with pytest.raises(
        AuthoringValidationError,
        match=r"ir\.query\.invalid.*stored query expressions require local record fields",
    ):
        compile_ir(app.snapshot())


def test_projection_context_values_cannot_substitute_another_projection_with_the_same_fields() -> (
    None
):
    from dryv.author.modules.persistence.transaction import Transaction
    from dryv.author.modules.persistence.transaction_values import Scope
    from dryv.author.modules.persistence.transactions import TransactionBuilder

    domain = dryv.Group("projection_context_identity")
    Text = domain.property("Text", dryv.Property.string())

    @domain.schema("Source")
    class Source(dryv.Schema):
        title = dryv.Field(Text)

    one = domain.projection(
        "One", dryv.Projection(Source).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Source.title)
    )
    two = domain.projection(
        "Two", dryv.Projection(Source).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Source.title)
    )

    class Check(dryv.Context):
        value = dryv.slot(one)

    identity = domain.computation(
        "Identity", contexts=Check, output=one, build=lambda context: context.field(Check.value)
    )
    wrong = Transaction[dryv.Schema](TransactionBuilder(), two, Scope())
    with pytest.raises(dryv.AuthoringError, match="different schema or projection"):
        wrong.evaluate("wrong", identity, dryv.bind(Check.value, wrong.input))


def test_untyped_callers_cannot_use_rule_handles_as_computations() -> None:
    from collections.abc import Callable
    from typing import cast

    from dryv.author.modules.persistence.transaction import Transaction
    from dryv.author.modules.persistence.transaction_values import Scope
    from dryv.author.modules.persistence.transactions import TransactionBuilder

    from capability_examples.controlflow import Positive, Request

    tx = Transaction(TransactionBuilder(), Request, Scope())
    evaluate = cast(Callable[[str, object], object], tx.evaluate)
    compute = cast(Callable[[object], object], dryv.computed)
    with pytest.raises(dryv.AuthoringError, match="computation"):
        evaluate("invalid", Positive)
    with pytest.raises(dryv.AuthoringError, match="computation"):
        compute(Positive)
