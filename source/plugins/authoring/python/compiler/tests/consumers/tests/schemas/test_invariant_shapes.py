"""An explicit named composite can describe reusable invariant value requirements."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_explicit_composite_invariant_context_can_be_reused_by_compatible_schemas() -> None:
    domain = dryv.Group("invariant_shape")
    Count = domain.property("Count", dryv.Property.integer())
    Text = domain.property("Text", dryv.Property.string())

    class Quantity(dryv.Composite):
        quantity = dryv.Field(Count)

    QuantityValue = domain.property("Quantity", dryv.Property.composite(Quantity))

    class Check(dryv.Context):
        value = dryv.slot(QuantityValue)

    positive = domain.expression(
        "QuantityPositive",
        contexts=Check,
        build=lambda context: dryv.expression.greater_than(
            context.field(Check.value).field(Quantity.quantity), dryv.expression.value(0)
        ),
    )

    @domain.schema("CartItem")
    class CartItem(dryv.Schema):
        quantity = dryv.Field(Count)
        label = dryv.Field(Text)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("positive", positive),)

    @domain.schema("Request")
    class Request(dryv.Schema):
        quantity = dryv.Field(Count)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("positive", positive),)

    ir = compile_ir(dryv.App("invariant_shape").groups(domain).snapshot())
    assert validate_runtime_ir(ir).valid
    assert len(ir.expressions) == 1
    assert set(ir.schemas) == {"invariant_shape.CartItem", "invariant_shape.Request"}


@pytest.mark.parametrize("mode", ["missing", "property", "nullable", "optional", "array"])
def test_reusable_invariant_shape_rejects_incompatible_fields_and_failed_capture_recovers(
    mode: str,
) -> None:
    domain = dryv.Group("shape_recovery")
    Count = domain.property("Count", dryv.Property.integer())
    OtherCount = domain.property("OtherCount", dryv.Property.integer())

    class Quantity(dryv.Composite):
        quantity = dryv.Field(Count)

    QuantityValue = domain.property("Quantity", dryv.Property.composite(Quantity))

    class Check(dryv.Context):
        value = dryv.slot(QuantityValue)

    rule = domain.expression(
        "Positive",
        contexts=Check,
        build=lambda context: dryv.expression.greater_than(
            context.field(Check.value).field(Quantity.quantity), dryv.expression.value(0)
        ),
    )
    enabled = True

    @domain.schema("Candidate")
    class Candidate(dryv.Schema):
        other = dryv.Field(Count)
        if mode != "missing":
            quantity = (
                dryv.Field(Count).nullable()
                if mode == "nullable"
                else dryv.Field(Count).optional()
                if mode == "optional"
                else dryv.Field(OtherCount)
                if mode == "property"
                else dryv.Field(Count).array()
                if mode == "array"
                else dryv.Field(Count)
            )

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("positive", rule),) if enabled else ()

    application = dryv.App("shape_recovery").groups(domain)
    with pytest.raises(dryv.AuthoringError, match="Invariant value contract field 'quantity'"):
        application.snapshot()
    enabled = False
    assert validate_runtime_ir(compile_ir(application.snapshot())).valid


def test_reusable_composite_invariant_context_matches_independent_typescript(
    tmp_path: Path,
) -> None:
    from capability_examples.invariantshape import app

    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "invariantshape")
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_reusable_composite_invariant_compiles_through_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "invariantshape_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


@pytest.mark.parametrize(
    ("minimum", "maximum", "accepted"),
    [(1, 4, False), (2, None, False), (2, 5, False), (2, 4, True), (3, 3, True)],
)
def test_invariant_value_contract_checks_collection_cardinality(
    minimum: int, maximum: int | None, accepted: bool
) -> None:
    domain = dryv.Group("invariant_cardinality")
    Count = domain.property("Count", dryv.Property.integer())

    class Quantities(dryv.Composite):
        values = dryv.Field(Count).array(min=2, max=4)

    Value = domain.property("Quantities", dryv.Property.composite(Quantities))

    class Check(dryv.Context):
        value = dryv.slot(Value)

    rule = domain.expression(
        "ExplicitRequirements", contexts=Check, build=lambda context: dryv.expression.value(True)
    )

    @domain.schema("Target")
    class Target(dryv.Schema):
        values = dryv.Field(Count).array(min=minimum, max=maximum)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("requirements", rule),)

    app = dryv.App("invariant_cardinality").groups(domain)
    if accepted:
        assert validate_runtime_ir(compile_ir(app.snapshot())).valid
    else:
        with pytest.raises(dryv.AuthoringError, match="Invariant value contract field 'values'"):
            app.snapshot()
