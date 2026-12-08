"""Author-only context and output contracts remain owned, reachable dependencies."""

import pytest
from dryv.author import dryv


def test_context_schema_must_be_composed_and_failed_capture_can_recover() -> None:
    local = dryv.Group("local_context")
    foreign = dryv.Group("foreign_context")
    Text = foreign.property("Text", dryv.Property.string())

    @foreign.schema("Record")
    class Record(dryv.Schema):
        name = dryv.Field(Text)

    class Context(dryv.Context):
        record = dryv.slot(Record)

    local.expression(
        "Named",
        contexts=Context,
        build=lambda context: dryv.expression.equal(
            context.field(Context.record).field(Record.name), dryv.expression.value("name")
        ),
    )
    app = dryv.App("context_reachability").groups(local)
    with pytest.raises(dryv.AuthoringError, match="composed graph"):
        app.snapshot()
    app.groups(foreign)
    assert app.snapshot().declarations


def test_expression_callbacks_reject_foreign_contexts_with_matching_slot_names() -> None:
    group = dryv.Group("context_scope")
    Text = group.property("Text", dryv.Property.string())

    class Local(dryv.Context):
        name = dryv.slot(Text)

    class Other(dryv.Context):
        name = dryv.slot(Text)

    value = dryv.expression.equal(
        dryv.Environment(Other).field(Other.name), dryv.expression.value("name")
    )
    with pytest.raises(dryv.AuthoringError, match="different context"):
        group.expression("Wrong", contexts=Local, build=lambda _: value)
    with pytest.raises(dryv.AuthoringError, match="explicit context"):
        group.expression("Hidden", value)
    with pytest.raises(dryv.AuthoringError, match="different context"):
        group.computation(
            "WrongValue",
            contexts=Local,
            output=Text,
            build=lambda _: dryv.Environment(Other).field(Other.name),
        )


def test_context_registration_is_deferred_until_snapshot() -> None:
    group = dryv.Group("deferred_context")
    Text = group.property("Text", dryv.Property.string())

    class Record(dryv.Schema):
        name = dryv.Field(Text)

    class Context(dryv.Context):
        record = dryv.slot(Record)

    group.expression(
        "Named",
        contexts=Context,
        build=lambda context: dryv.expression.equal(
            context.field(Context.record).field(Record.name), dryv.expression.value("name")
        ),
    )
    app = dryv.App("deferred_context").groups(group)
    with pytest.raises(dryv.AuthoringError, match="not been registered"):
        app.snapshot()
    group.schema("Record")(Record)
    assert app.snapshot().declarations


def test_context_dependency_checks_include_unused_computation_outputs() -> None:
    local = dryv.Group("local_output")
    foreign = dryv.Group("foreign_output")
    Number = foreign.property("Number", dryv.Property.integer())

    class Context(dryv.Context):
        """A literal computation still declares its output property explicitly."""

    local.computation(
        "Number", contexts=Context, output=Number, build=lambda _: dryv.expression.value(1)
    )
    app = dryv.App("output_reachability").groups(local)
    with pytest.raises(dryv.AuthoringError, match="composed graph"):
        app.snapshot()
    app.groups(foreign)
    assert app.snapshot().declarations


def test_context_ownership_survives_logical_and_arithmetic_composition() -> None:
    group = dryv.Group("composed_context")
    Flag = group.property("Flag", dryv.Property.boolean())
    Number = group.property("Number", dryv.Property.integer())

    class Local(dryv.Context):
        flag = dryv.slot(Flag)
        number = dryv.slot(Number)

    class Other(dryv.Context):
        flag = dryv.slot(Flag)
        number = dryv.slot(Number)

    foreign = dryv.Environment(Other)
    combined = dryv.expression.not_(
        dryv.expression.all_of(
            dryv.expression.any_of(foreign.field(Other.flag), dryv.expression.value(False)),
            dryv.expression.value(True),
        )
    )
    with pytest.raises(dryv.AuthoringError, match="different context"):
        group.expression("Wrong", contexts=Local, build=lambda _: combined)
    computed = dryv.expression.add(foreign.field(Other.number), dryv.expression.value(1))
    with pytest.raises(dryv.AuthoringError, match="different context"):
        group.computation("WrongValue", contexts=Local, output=Number, build=lambda _: computed)
    with pytest.raises(dryv.AuthoringError, match="explicit context"):
        group.computation("Hidden", computed)


def test_unbound_spatial_calculations_retain_their_authored_schema_dependency() -> None:
    local = dryv.Group("local_spatial")
    foreign = dryv.Group("foreign_spatial")

    @foreign.schema("Boundary")
    class Boundary(dryv.Schema):
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)

    local.computation("Area", dryv.expression.area(Boundary.outline))
    app = dryv.App("spatial_reachability").groups(local)
    with pytest.raises(dryv.AuthoringError, match="composed graph"):
        app.snapshot()
    app.groups(foreign)
    assert app.snapshot().declarations
