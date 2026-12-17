"""Read-local expression contexts must retain their authored schema ownership."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv


def test_computed_selection_and_rules_reject_same_named_foreign_record_fields() -> None:
    group = dryv.Group("readownership")
    Number = group.property("Number", dryv.Property.integer())

    @group.schema("First")
    class First(dryv.Schema):
        amount = dryv.Field(Number)

    @group.schema("Other")
    class Other(dryv.Schema):
        amount = dryv.Field(Number)

    class FirstContext(dryv.Context):
        record = dryv.slot(First)

    Score = group.computation(
        "Score",
        contexts=FirstContext,
        output=Number,
        build=lambda context: context.field(FirstContext.record).field(First.amount),
    )
    allowed = group.expression(
        "Allowed",
        contexts=FirstContext,
        build=lambda context: dryv.expression.equal(
            context.field(FirstContext.record).field(First.amount), dryv.expression.value(1)
        ),
    )

    @dryv.shape(source=Other)
    class OtherView(dryv.Shape):
        score = dryv.computed(Score)

    with pytest.raises(dryv.AuthoringError, match="different schema"):
        dryv.Read(Other).most(100).select(OtherView)
    with pytest.raises(dryv.AuthoringError, match="different schema"):
        dryv.Read(Other).most(100).select(Other.amount).rules(allowed)


def test_spatial_computation_sources_cannot_be_rebound_to_same_named_foreign_fields() -> None:
    group = dryv.Group("readspatialownership")
    Number = group.property("Number", dryv.Property.number.double())

    @group.schema("First")
    class First(dryv.Schema):
        location = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)

    @group.schema("Other")
    class Other(dryv.Schema):
        location = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)

    class Context(dryv.Context):
        """No declared context; spatial field handles still carry their owner."""

    Score = group.computation(
        "Area",
        contexts=Context,
        output=Number,
        build=lambda _: dryv.expression.area(First.location),
    )

    @dryv.shape(source=Other)
    class OtherView(dryv.Shape):
        area = dryv.computed(Score)

    with pytest.raises(dryv.AuthoringError, match="different schema"):
        dryv.Read(Other).most(100).select(OtherView)


def test_inherited_read_context_has_typescript_parity_and_subprocess_evidence(
    tmp_path: Path,
) -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    from capability_examples.readownership import app
    from tests.support.compilation import typescript_example

    actual = compile_ir(app.snapshot())
    assert validate_runtime_ir(actual).valid
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "readownership")
    )
    entry = Path(__file__).resolve().parents[2] / "readownership_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(captured.state))
