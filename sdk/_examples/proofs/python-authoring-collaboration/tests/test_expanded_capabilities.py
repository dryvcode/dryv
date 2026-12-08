"""Expanded declarations checked through independent SDK and Engine behavior."""

from enum import StrEnum

import dryv.author as current
import pytest
from dryv.author.transactions import TransactionBuilder
from dryv.compiler.mapping import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from authoring_preview import dryv
from authoring_preview.transactions import Scope, Transaction, Value


def test_property_constraints_and_enum_defaults_match_official_sdk() -> None:
    class State(StrEnum):
        OPEN = "open"
        CLOSED = "closed"

    group = dryv.Group("properties")
    group.property(
        "Label",
        dryv.Property.string()
        .length(min=2, max=80)
        .pattern(starts=("a",))
        .description("Label")
        .examples("abc"),
    )
    group.property(
        "Count", dryv.Property.number.integer(bits=32).range(min=0, max=99).multiple_of(3)
    )
    group.property("Enabled", dryv.Property.boolean())
    group.property("State", dryv.Property.enum(State))
    actual = compile_ir(dryv.App("properties").groups(group).snapshot())
    legacy = current.dryv.group("properties")
    legacy.properties(
        {
            "Label": current.prop.string()
            .length(min=2, max=80)
            .pattern(starts=("a",))
            .description("Label")
            .examples("abc"),
            "Count": current.prop.number.integer(bits=32).range(min=0, max=99).multiple_of(3),
            "Enabled": current.prop.boolean(),
            "State": current.prop.enum({"OPEN": "open", "CLOSED": "closed"}),
        }
    )
    expected = compile_ir(current.dryv.app("properties").groups(legacy).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_http_representations_response_headers_and_other_facets_match_official_sdk() -> None:
    group = dryv.Group("interfaces")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Message")
    class Message(dryv.Schema):
        value = dryv.Field(text)

    endpoint = group.feature("Transport").operation(
        "Echo", dryv.Operation(input=Message, output=Message)
    )
    endpoint.facets(
        dryv.OperationFacets(
            http=dryv.Http.post("/echo")
            .input(endpoint.input, dryv.body(dryv.xml()))
            .output(
                endpoint.output,
                dryv.respond(
                    200, dryv.xml(), headers=(dryv.response_header("X-Value", field=Message.value),)
                ),
            ),
            websocket=dryv.WebSocket("/echo"),
            rpc=dryv.Rpc("echo"),
            schedule=dryv.Schedule(dryv.Interval(60)),
        )
    )
    actual = compile_ir(dryv.App("interfaces").groups(group).provides(endpoint).snapshot())
    legacy = current.dryv.group("interfaces")
    values = legacy.properties({"Text": current.prop.string()})
    models = legacy.schemas({"Message": current.schema({"value": current.field(values.Text)})})
    operation = current.operation().inputs(models.Message).outputs(models.Message)
    operation.facets(
        http=current.http("POST", "/echo")
        .input(operation.input(0), current.body(current.xml()))
        .output(
            operation.output(0),
            current.respond(
                200, current.xml(), headers=(current.response_header("X-Value", field="value"),)
            ),
        ),
        websocket=current.websocket("/echo"),
        rpc=current.rpc("echo"),
        schedule=current.schedule(current.interval(60)),
    )
    refs = legacy.feature("Transport").operations({"Echo": operation})
    expected = compile_ir(
        current.dryv.app("interfaces").groups(legacy).provides(refs.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_mutation_assignments_match_independent_official_sdk() -> None:
    group = dryv.Group("mutations")
    uid = group.property("Id", dryv.Property.string.uuid())
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Record", role=dryv.SchemaRole.ENTITY)
    class Record(dryv.Schema):
        id = dryv.Field(uid).system()
        title = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("records").identity(cls.id))

    @group.projection("Result", source=Record, purpose=dryv.ProjectionPurpose.READ)
    class Result(dryv.Schema):
        id = dryv.Field.project(Record.id)
        title = dryv.Field.project(Record.title)

    class Request(dryv.Input):
        title = dryv.Field(text)

    endpoint = group.operation(
        "Create", dryv.Operation(input=Request, output=Result).role(dryv.OperationRole.CREATE)
    )
    endpoint.mutation(
        dryv.Mutation.create(Record)
        .set(
            dryv.assign(Record.id, dryv.generated_uuid()),
            dryv.assign(Record.title, dryv.from_input(endpoint.input.field(Request.title))),
        )
        .returning(Result)
    )
    actual = compile_ir(
        dryv.App("mutations")
        .groups(group)
        .stores(Database)
        .provides(endpoint)
        .access_store(write=True)
        .snapshot()
    )
    legacy = current.dryv.group("mutations").facets(storage_store="main")
    values = legacy.properties({"Id": current.prop.string.uuid(), "Text": current.prop.string()})
    schemas = legacy.schemas(
        {
            "Record": current.schema(
                {"id": current.field(values.Id).system(), "title": current.field(values.Text)}
            )
            .role("entity")
            .facets(storage=current.storage("records").primary_key("id"))
        }
    )
    results = legacy.schemas(
        {
            "Result": current.schema().projection(
                current.projection(schemas.Record).read().pick("id", "title")
            )
        }
    )
    operation = current.operation().role("create").inputs(title=values.Text).outputs(results.Result)
    operation.mutation(
        current.mutation.create(schemas.Record)
        .set(
            current.assign(schemas.Record.field("id"), current.generated_uuid()),
            current.assign(schemas.Record.field("title"), current.from_input(operation.input(0))),
        )
        .returning(results.Result)
    )
    operations = legacy.operations({"Create": operation})
    expected = compile_ir(
        current.dryv.app("mutations")
        .groups(legacy)
        .stores({"main": current.store()})
        .provides(operations.Create)
        .access_store("main", write=True)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_nested_transaction_scopes_accept_ancestors_and_reject_escaped_children() -> None:
    group = dryv.Group("nested")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Record")
    class Record(dryv.Schema):
        value = dryv.Field(text)

    allowed = group.expression("Allowed", dryv.expression.value(True))
    raw = TransactionBuilder()
    root = Transaction(raw, Record, Scope())
    captured: list[Value[str]] = []

    def yes(child: dryv.Transaction[Record]) -> None:
        # Ancestor values remain visible in a child; child values do not escape.
        child.require(allowed, group.failure("Denied", "denied"))
        captured.append(child.input.field(Record.value))
        child.savepoint("recoverable", lambda inner: None)

    root.branch("choose", allowed, yes=yes)
    assert raw.declarations[0].kind == "branch"
    assert raw.declarations[0].steps[1].kind == "savepoint"
    assert not captured[0].scope.active
    from authoring_preview.transactions import bound_values

    with pytest.raises(current.AuthoringError, match="escaped"):
        bound_values(Record, (dryv.bind(Record.value, captured[0]),), root.scope)


def test_input_and_response_ownership_are_rejected() -> None:
    group = dryv.Group("owners")
    text = group.property("Text", dryv.Property.string())

    @group.schema("One")
    class One(dryv.Schema):
        value = dryv.Field(text)

    @group.schema("Two")
    class Two(dryv.Schema):
        value = dryv.Field(text)

    first = dryv.Operation(input=One, output=One)
    second = dryv.Operation(input=Two, output=Two)
    with pytest.raises(current.AuthoringError, match="different output schema"):
        dryv.Http.get("/").output(
            first.output, dryv.respond(200, headers=(dryv.response_header("X", field=Two.value),))
        )
    with pytest.raises(current.AuthoringError, match="different operation"):
        first.idempotent_by(second.input)


def test_partitioning_and_indexes_match_official_sdk() -> None:
    group = dryv.Group("partitions")
    number = group.property("Number", dryv.Property.integer())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Record", role=dryv.SchemaRole.ENTITY)
    class Record(dryv.Schema):
        id = dryv.Field(number)
        region = dryv.Field(number)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("records")
                .identity(cls.id)
                .index(cls.region, name="ByRegion")
                .partitioning(
                    dryv.Partitioning(
                        strategy="hash",
                        keys=(cls.id,),
                        partitions=(
                            dryv.Partition("p0", dryv.Bound.hash(2, 0)),
                            dryv.Partition("p1", dryv.Bound.hash(2, 1)),
                        ),
                    )
                )
            )

    actual = compile_ir(dryv.App("partitions").groups(group).stores(Database).snapshot())
    legacy = current.dryv.group("partitions").facets(storage_store="main")
    values = legacy.properties({"Number": current.prop.number.integer()})
    legacy.schemas(
        {
            "Record": current.schema(
                {"id": current.field(values.Number), "region": current.field(values.Number)}
            )
            .role("entity")
            .facets(
                storage=current.storage("records")
                .primary_key("id")
                .indexes(
                    {"fields": ("region",), "name": "ByRegion", "unique": False, "method": "btree"}
                )
                .partitioning(
                    current.partitioning(
                        strategy="hash",
                        keys=("id",),
                        partitions=(
                            current.partition("p0", current.hash_bound(2, 0)),
                            current.partition("p1", current.hash_bound(2, 1)),
                        ),
                    )
                )
            )
        }
    )
    expected = compile_ir(
        current.dryv.app("partitions").groups(legacy).stores({"main": current.store()}).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_events_emissions_and_listener_contracts_match_official_sdk() -> None:
    group = dryv.Group("events")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Message")
    class Message(dryv.Schema):
        value = dryv.Field(text)

    source = group.operation("Source", dryv.Operation(output=Message))
    listener = group.operation("Listener", dryv.Operation(input=Message))
    changed = group.event("Changed", dryv.Event(payload=Message).listeners(listener))
    source.emission(changed, dryv.Emission.output(source.output))
    actual = compile_ir(dryv.App("events").groups(group).provides(source, listener).snapshot())
    legacy = current.dryv.group("events")
    values = legacy.properties({"Text": current.prop.string()})
    schemas = legacy.schemas({"Message": current.schema({"value": current.field(values.Text)})})
    source_raw = current.operation().outputs(schemas.Message)
    listener_raw = current.operation().inputs(schemas.Message)
    operations = legacy.operations({"Source": source_raw, "Listener": listener_raw})
    events = legacy.events(
        {"Changed": current.event().payload(schemas.Message).listeners(operations.Listener)}
    )
    source_raw.emission(events.Changed, current.event_output())
    expected = compile_ir(
        current.dryv.app("events")
        .groups(legacy)
        .provides(operations.Source, operations.Listener)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    with pytest.raises(current.AuthoringError, match="different operation"):
        listener.emission(changed, dryv.Emission.output(source.output))


def test_nested_schema_fields_preserve_references_without_extra_schemas() -> None:
    group = dryv.Group("nestedfields")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Outer")
    class Outer(dryv.Schema):
        child = dryv.Field(lambda: Inner)

    @group.schema("Inner")
    class Inner(dryv.Schema):
        value = dryv.Field(text)

    actual = compile_ir(dryv.App("nestedfields").groups(group).snapshot())
    legacy = current.dryv.group("nestedfields")
    values = legacy.properties({"Text": current.prop.string()})
    inner = legacy.schemas({"Inner": current.schema({"value": current.field(values.Text)})})
    legacy.schemas({"Outer": current.schema({"child": current.field(inner.Inner)})})
    expected = compile_ir(current.dryv.app("nestedfields").groups(legacy).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert Outer.child.owner is Outer


def test_named_input_order_and_scalar_outputs_match_official_sdk() -> None:
    group = dryv.Group("scalarports")
    text = group.property("Text", dryv.Property.string())

    class Request(dryv.Input):
        z = dryv.Field(text)
        a = dryv.Field(text)

    endpoint = group.operation("Echo", dryv.Operation(input=Request, output=text))
    assert endpoint.input.field(Request.z).port.index == 0
    assert endpoint.input.field(Request.a).port.index == 1
    actual = compile_ir(dryv.App("scalarports").groups(group).provides(endpoint).snapshot())
    legacy = current.dryv.group("scalarports")
    values = legacy.properties({"Text": current.prop.string()})
    operations = legacy.operations(
        {"Echo": current.operation().inputs(z=values.Text, a=values.Text).outputs(values.Text)}
    )
    expected = compile_ir(
        current.dryv.app("scalarports").groups(legacy).provides(operations.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)

    assert not hasattr(dryv, "Output")


def test_named_ports_never_discard_schema_field_semantics() -> None:
    group = dryv.Group("portsemantics")
    text = group.property("Text", dryv.Property.string())

    class Invalid(dryv.Input):
        value = dryv.Field(text).system()

    with pytest.raises(current.AuthoringError, match="unmodified value references"):
        dryv.Operation(input=Invalid)


def test_property_metadata_builders_do_not_mutate_their_source() -> None:
    original = dryv.Property.string()
    explained = original.explain("info", "Explanation for the derived declaration")
    group = dryv.Group("metadatacopy")
    group.property("Plain", original)
    actual = compile_ir(dryv.App("metadatacopy").groups(group).snapshot())
    assert not actual.properties.primitives["metadatacopy.Plain"].explanations
    assert explained is not original
