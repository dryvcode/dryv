from __future__ import annotations

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.schema.schemas import change_binding as native_change_binding
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_storage_hooks_use_typed_change_sources_and_match_official_sdk() -> None:
    group = dryv.Group("hooks")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    class NotifyInput(dryv.Input):
        id = dryv.Field(text)

    notify = group.operation("Notify", dryv.Operation(input=NotifyInput))

    @group.schema("Record", role=dryv.SchemaRole.ENTITY)
    class Record(dryv.Schema):
        id = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("records").hook(
                    "NotifyCreated",
                    notify,
                    dryv.bind(notify.input.field(NotifyInput.id), dryv.Change.current(cls.id)),
                    event="insert",
                    timing="after-commit",
                    coverage="managed-writes",
                )
            )

    actual = compile_ir(
        dryv.App("hooks").groups(group).stores(Database).provides(notify).snapshot()
    )
    official = native_dryv.group("hooks").facets(storage_store="main")
    values = official.properties({"Text": native_prop.string()})
    operations = official.operations({"Notify": native_operation().inputs(id=values.Text)})
    official.schemas(
        {
            "Record": native_schema({"id": native_field(values.Text)})
            .role("entity")
            .facets(
                storage=native_storage("records")
                .primary_key("id")
                .hook(
                    "NotifyCreated",
                    event="insert",
                    timing="after-commit",
                    coverage="managed-writes",
                    operation=operations.Notify,
                    inputs={"id": native_change_binding("current", "id")},
                )
            )
        }
    )
    expected = compile_ir(
        native_dryv.app("hooks")
        .groups(official)
        .stores({"main": native_store()})
        .provides(operations.Notify)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert Record.id.owner is Record
    other = group.operation("Other", dryv.Operation(input=NotifyInput))
    binding = dryv.bind(other.input.field(NotifyInput.id), dryv.Change.current(Record.id))
    with pytest.raises(native_AuthoringError, match="another operation"):
        dryv.Storage("records").hook(
            "Wrong",
            notify,
            binding,
            event="insert",
            timing="after-commit",
            coverage="managed-writes",
        )
    with pytest.raises(native_AuthoringError, match="unavailable"):
        dryv.Storage("records").hook(
            "Previous",
            notify,
            dryv.bind(notify.input.field(NotifyInput.id), dryv.Change.previous(Record.id)),
            event="insert",
            timing="after-commit",
            coverage="managed-writes",
        )


def test_composites_reject_schema_only_semantics_instead_of_dropping_them() -> None:
    group = dryv.Group("composite_semantics")
    text = group.property("Text", dryv.Property.string())

    class WithDefault(dryv.Composite):
        title = dryv.Field(text).default("hidden")

    with pytest.raises(native_AuthoringError, match="composite"):
        dryv.Property.composite(WithDefault)

    class WithStorage(dryv.Composite):
        title = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("wrong"))

    with pytest.raises(native_AuthoringError, match="composite"):
        dryv.Property.composite(WithStorage)


def test_schema_invariants_are_local_fresh_contracts_with_typescript_parity(tmp_path: Path) -> None:
    from dryv.author.schema import Invariant
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    group = dryv.Group("invariants")
    amount = group.property("Amount", dryv.Property.integer())
    calls: list[str] = []
    enabled = True

    @group.schema("Item")
    class Item(dryv.Schema):
        quantity = dryv.Field(amount)

        @classmethod
        def invariants(cls) -> tuple[Invariant, ...]:
            calls.append("invariants")
            return (
                (Invariant("Positive", positive, message="Quantity must be positive"),)
                if enabled
                else ()
            )

    class Check(dryv.Context):
        value = dryv.slot(Item)

    positive = group.expression(
        "Positive",
        contexts=Check,
        build=lambda context: dryv.expression.greater_than(
            context.field(Check.value).field(Item.quantity), dryv.expression.value(0)
        ),
    )
    app = dryv.App("invariants").groups(group)
    first = compile_ir(app.snapshot())
    enabled = False
    second = compile_ir(app.snapshot())
    assert calls == ["invariants", "invariants"]
    assert first.schemas["invariants.Item"].invariants
    assert not second.schemas["invariants.Item"].invariants
    assert semantic_ir_digest(first) == semantic_ir_digest(
        typescript_example(tmp_path, "invariants")
    )
    entry = tmp_path / "author.py"
    entry.write_text("""from dryv.author import dryv
from dryv.author.schema import Invariant

group = dryv.Group("invariants")
Amount = group.property("Amount", dryv.Property.integer())

@group.schema("Item")
class Item(dryv.Schema):
    quantity = dryv.Field(Amount)

    @classmethod
    def invariants(cls) -> tuple[Invariant, ...]:
        return (Invariant("Positive", Positive, message="Quantity must be positive"),)

class Check(dryv.Context):
    value = dryv.slot(Item)

Positive = group.expression("Positive", contexts=Check, build=lambda context:
    dryv.expression.greater_than(context.field(Check.value).field(Item.quantity), dryv.expression.value(0)))
app = dryv.App("invariants").groups(group)
""")
    captured = capture_author_entrypoint(str(entry))
    assert semantic_ir_digest(compile_ir(captured.state)) == semantic_ir_digest(first)


def test_invariant_hooks_are_local_and_failed_capture_can_recover() -> None:
    from dryv.author import AuthoringError
    from dryv.author.schema import Invariant

    domain = dryv.Group("localrules")
    text = domain.property("Text", dryv.Property.string())
    always = domain.expression("Always", dryv.expression.value(True))
    names: list[str] = []
    broken = True

    @domain.schema("Base", abstract=True)
    class Base(dryv.Schema):
        value = dryv.Field(text)

        @classmethod
        def invariants(cls) -> tuple[Invariant, ...]:
            names.append("Base")
            if broken:
                raise AuthoringError("Broken invariant hook")
            return (Invariant("Valid", always),)

    @domain.schema("Child")
    class Child(Base):
        pass

    app = dryv.App("localrules").groups(domain)
    with pytest.raises(AuthoringError, match="Broken invariant"):
        app.snapshot()
    broken = False
    ir = compile_ir(app.snapshot())
    assert names == ["Base", "Base"]
    assert ir.schemas["localrules.Base"].invariants
    assert not ir.schemas["localrules.Child"].invariants
    assert semantic_ir_digest(ir) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_invariant_contexts_remain_engine_validated_and_references_reachable() -> None:
    from dryv.author.schema import Invariant
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    domain = dryv.Group("rulescope")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("Item")
    class Item(dryv.Schema):
        value = dryv.Field(text)

        @classmethod
        def invariants(cls) -> tuple[Invariant, ...]:
            return (Invariant("Allowed", rule),)

    class WrongContext(dryv.Context):
        other = dryv.slot(text)

    rule = domain.expression(
        "Allowed",
        contexts=WrongContext,
        build=lambda context: dryv.expression.equal(
            context.field(WrongContext.other), dryv.expression.value("yes")
        ),
    )
    with pytest.raises(AuthoringValidationError, match=r"ir\.schema\.invariant_unknown_context"):
        compile_ir(dryv.App("rulescope").groups(domain).snapshot())


def test_intrinsic_fields_preserve_canonical_types_without_extra_properties(tmp_path: Path) -> None:
    from dryv.author.schema.geometry import POINT, XYZ

    domain = dryv.Group("intrinsic")

    @domain.schema("Payload")
    class Payload(dryv.Schema):
        unknown = dryv.Field.unknown()
        dynamic = dryv.Field.dynamic().optional()
        position = dryv.Field.geometry(shape=POINT, srid=4326, axes=XYZ, geography=True)

    actual = compile_ir(dryv.App("intrinsic").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "intrinsic")
    )
    assert not any(actual.properties.model_dump().values())
    with pytest.raises(dryv.AuthoringError, match="SRID"):
        dryv.Field.geometry(shape=POINT, srid=-1)


def test_generated_fields_keep_typed_computations_and_explicit_storage(tmp_path: Path) -> None:
    domain = dryv.Group("generation")
    identifier = domain.property("Id", dryv.Property.string.uuid())
    money = domain.property("Money", dryv.Property.number.money(precision=18, scale=2))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Amounts", abstract=True)
    class Amounts(dryv.Schema):
        id = dryv.Field(identifier)
        subtotal = dryv.Field(money)

    class Calculation(dryv.Context):
        value = dryv.slot(Amounts)

    Gross = domain.computation(
        "Gross",
        contexts=Calculation,
        output=money,
        build=lambda context: dryv.expression.multiply(
            context.field(Calculation.value).field(Amounts.subtotal), dryv.expression.value(1.5)
        ),
    )

    @domain.schema("Line", role=dryv.SchemaRole.ENTITY)
    class Line(Amounts):
        gross = dryv.Field(money).system().generated(Gross)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("lines").identity(cls.id))

    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    with pytest.raises(AuthoringValidationError, match=r"ir\.schema\.generated_expression"):
        compile_ir(dryv.App("generation").groups(domain).stores(Database).snapshot())


def test_spatial_generation_keeps_field_ownership_and_existing_engine_rules(tmp_path: Path) -> None:
    domain = dryv.Group("spatialgeneration")
    identifier = domain.property("Id", dryv.Property.string.uuid())
    AreaValue = domain.property("Area", dryv.Property.number.double())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Boundary", abstract=True)
    class Boundary(dryv.Schema):
        id = dryv.Field(identifier)
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
        maybe_outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326).nullable()

    Area = domain.computation("Area", dryv.expression.area(Boundary.outline))
    Center = domain.computation("Center", dryv.expression.centroid(Boundary.outline))
    Envelope = domain.computation("Envelope", dryv.expression.envelope(Boundary.outline))
    MaybeArea = domain.computation("MaybeArea", dryv.expression.area(Boundary.maybe_outline))

    @domain.schema("Place", role=dryv.SchemaRole.ENTITY)
    class Place(Boundary):
        area = dryv.Field(AreaValue).system().generated(Area)
        maybe_area = dryv.Field(AreaValue).system().nullable().generated(MaybeArea)
        center = dryv.Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326).generated(Center)
        envelope = dryv.Field.geometry(shape=dryv.GeometryKind.ANY, srid=4326).generated(Envelope)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("places").identity(cls.id))

    actual = compile_ir(dryv.App("spatialgeneration").groups(domain).stores(Database).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "spatialgeneration")
    )


def test_spatial_source_identity_cannot_rebind_by_matching_field_names() -> None:
    domain = dryv.Group("spatialscope")
    AreaValue = domain.property("Area", dryv.Property.number.double())

    @domain.schema("Other")
    class Other(dryv.Schema):
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)

    rule = domain.computation("OtherArea", dryv.expression.area(Other.outline))

    @domain.schema("Place")
    class Place(dryv.Schema):
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
        area = dryv.Field(AreaValue).generated(rule).nullable().description("Wrong owner")

    with pytest.raises(dryv.AuthoringError, match="source belongs to a different schema"):
        dryv.App("spatialscope").groups(domain).snapshot()


def test_expression_context_schema_identity_is_checked_at_its_consumer() -> None:
    domain = dryv.Group("expressionowners")
    count = domain.property("Count", dryv.Property.integer())

    @domain.schema("Foreign")
    class Foreign(dryv.Schema):
        value = dryv.Field(count)

    class ForeignContext(dryv.Context):
        value = dryv.slot(Foreign)

    positive = domain.expression(
        "Positive",
        contexts=ForeignContext,
        build=lambda context: dryv.expression.greater_than(
            context.field(ForeignContext.value).field(Foreign.value), dryv.expression.value(0)
        ),
    )

    @domain.schema("Target")
    class Target(dryv.Schema):
        value = dryv.Field(count)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("Positive", positive),)

    with pytest.raises(dryv.AuthoringError, match="value context belongs to a different schema"):
        dryv.App("expressionowners").groups(domain).snapshot()
