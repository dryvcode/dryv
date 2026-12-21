"""Expanded declarations checked through independent SDK and Engine behavior."""

from enum import StrEnum

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.facets import RestOf
from dryv.author.modules.behavior.behavior import body as native_body
from dryv.author.modules.behavior.behavior import event as native_event
from dryv.author.modules.behavior.behavior import http as native_http
from dryv.author.modules.behavior.behavior import interval as native_interval
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.behavior.behavior import respond as native_respond
from dryv.author.modules.behavior.behavior import response_header as native_response_header
from dryv.author.modules.behavior.behavior import rpc as native_rpc
from dryv.author.modules.behavior.behavior import schedule as native_schedule
from dryv.author.modules.behavior.behavior import websocket as native_websocket
from dryv.author.modules.behavior.behavior import xml as native_xml
from dryv.author.modules.behavior.execution import event_output as native_event_output
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.persistence.partitioning import hash_bound as native_hash_bound
from dryv.author.modules.persistence.partitioning import partition as native_partition
from dryv.author.modules.persistence.partitioning import partitioning as native_partitioning
from dryv.author.modules.persistence.persistence import assign as native_assign
from dryv.author.modules.persistence.persistence import from_input as native_from_input
from dryv.author.modules.persistence.persistence import generated_uuid as native_generated_uuid
from dryv.author.modules.persistence.persistence import mutation as native_mutation
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope, Value
from dryv.author.modules.persistence.transactions import TransactionBuilder
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import projection as native_projection
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest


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
    legacy = native_dryv.group("properties")
    legacy.properties(
        {
            "Label": native_prop.string()
            .length(min=2, max=80)
            .pattern(starts=("a",))
            .description("Label")
            .examples("abc"),
            "Count": native_prop.number.integer(bits=32).range(min=0, max=99).multiple_of(3),
            "Enabled": native_prop.boolean(),
            "State": native_prop.enum({"OPEN": "open", "CLOSED": "closed"}),
        }
    )
    expected = compile_ir(native_dryv.app("properties").groups(legacy).snapshot())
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
            .req(body=RestOf(Message), media=dryv.xml())
            .res(
                200,
                headers=(dryv.response_header("X-Value", field=Message.value),),
                media=dryv.xml(),
            ),
            websocket=dryv.WebSocket("/echo"),
            rpc=dryv.Rpc("echo"),
            schedule=dryv.Schedule(dryv.Interval(60)),
        )
    )
    actual = compile_ir(dryv.App("interfaces").groups(group).provides(endpoint).snapshot())
    legacy = native_dryv.group("interfaces")
    values = legacy.properties({"Text": native_prop.string()})
    models = legacy.schemas({"Message": native_schema({"value": native_field(values.Text)})})
    operation = native_operation().inputs(models.Message).outputs(models.Message)
    operation.facets(
        http=native_http("POST", "/echo")
        .input(operation.input(0), native_body(native_xml()))
        .output(
            operation.output(0),
            native_respond(
                200, native_xml(), headers=(native_response_header("X-Value", field="value"),)
            ),
        ),
        websocket=native_websocket("/echo"),
        rpc=native_rpc("echo"),
        schedule=native_schedule(native_interval(60)),
    )
    refs = legacy.feature("Transport").operations({"Echo": operation})
    expected = compile_ir(
        native_dryv.app("interfaces").groups(legacy).provides(refs.Echo).snapshot()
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
        .access(StoreAccess(read=True, write=True))
        .snapshot()
    )
    legacy = native_dryv.group("mutations").facets(storage_store="main")
    values = legacy.properties({"Id": native_prop.string.uuid(), "Text": native_prop.string()})
    schemas = legacy.schemas(
        {
            "Record": native_schema(
                {"id": native_field(values.Id).system(), "title": native_field(values.Text)}
            )
            .role("entity")
            .facets(storage=native_storage("records").primary_key("id"))
        }
    )
    results = legacy.schemas(
        {
            "Result": native_schema().projection(
                native_projection(schemas.Record).read().pick("id", "title")
            )
        }
    )
    operation = native_operation().role("create").inputs(title=values.Text).outputs(results.Result)
    operation.mutation(
        native_mutation.create(schemas.Record)
        .set(
            native_assign(schemas.Record.field("id"), native_generated_uuid()),
            native_assign(schemas.Record.field("title"), native_from_input(operation.input(0))),
        )
        .returning(results.Result)
    )
    operations = legacy.operations({"Create": operation})
    expected = compile_ir(
        native_dryv.app("mutations")
        .groups(legacy)
        .stores({"main": native_store()})
        .provides(operations.Create)
        .add_store_access("main", write=True)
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
    from dryv.author.modules.persistence.transaction_values import bound_values

    with pytest.raises(native_AuthoringError, match="escaped"):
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
    group.operation("First", first)
    with pytest.raises(native_AuthoringError, match="belongs to a different output schema"):
        first.facets(
            dryv.OperationFacets(
                http=dryv.Http.get("/").res(
                    200, headers=(dryv.response_header("X", field=Two.value),)
                )
            )
        )
        dryv.App("owners").groups(group).snapshot()
    with pytest.raises(native_AuthoringError, match="different operation"):
        first.idempotent_by(second.input.field(Two.value), boundary="caller", retention=60)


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
    legacy = native_dryv.group("partitions").facets(storage_store="main")
    values = legacy.properties({"Number": native_prop.number.integer()})
    legacy.schemas(
        {
            "Record": native_schema(
                {"id": native_field(values.Number), "region": native_field(values.Number)}
            )
            .role("entity")
            .facets(
                storage=native_storage("records")
                .primary_key("id")
                .indexes(
                    {"fields": ("region",), "name": "ByRegion", "unique": False, "method": "btree"}
                )
                .partitioning(
                    native_partitioning(
                        strategy="hash",
                        keys=("id",),
                        partitions=(
                            native_partition("p0", native_hash_bound(2, 0)),
                            native_partition("p1", native_hash_bound(2, 1)),
                        ),
                    )
                )
            )
        }
    )
    expected = compile_ir(
        native_dryv.app("partitions").groups(legacy).stores({"main": native_store()}).snapshot()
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
    changed = group.event("Changed", dryv.Event(payload=Message).delivery(dryv.GUARANTEED))
    listener.on(changed)
    source.emission(changed, dryv.Emission.output(source.output))
    actual = compile_ir(dryv.App("events").groups(group).provides(source, listener).snapshot())
    legacy = native_dryv.group("events")
    values = legacy.properties({"Text": native_prop.string()})
    schemas = legacy.schemas({"Message": native_schema({"value": native_field(values.Text)})})
    source_raw = native_operation().outputs(schemas.Message)
    listener_raw = native_operation().inputs(schemas.Message)
    operations = legacy.operations({"Source": source_raw, "Listener": listener_raw})
    events = legacy.events(
        {
            "Changed": native_event()
            .payload(schemas.Message)
            .delivery("at-least-once")
            .listeners(operations.Listener)
        }
    )
    source_raw.emission(events.Changed, native_event_output())
    expected = compile_ir(
        native_dryv.app("events")
        .groups(legacy)
        .provides(operations.Source, operations.Listener)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    with pytest.raises(native_AuthoringError, match="different operation"):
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
    legacy = native_dryv.group("nestedfields")
    values = legacy.properties({"Text": native_prop.string()})
    inner = legacy.schemas({"Inner": native_schema({"value": native_field(values.Text)})})
    legacy.schemas({"Outer": native_schema({"child": native_field(inner.Inner)})})
    expected = compile_ir(native_dryv.app("nestedfields").groups(legacy).snapshot())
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
    legacy = native_dryv.group("scalarports")
    values = legacy.properties({"Text": native_prop.string()})
    operations = legacy.operations(
        {"Echo": native_operation().inputs(z=values.Text, a=values.Text).outputs(values.Text)}
    )
    expected = compile_ir(
        native_dryv.app("scalarports").groups(legacy).provides(operations.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)

    assert not hasattr(dryv, "Output")


def test_named_ports_never_discard_schema_field_semantics() -> None:
    group = dryv.Group("portsemantics")
    text = group.property("Text", dryv.Property.string())

    class Invalid(dryv.Input):
        value = dryv.Field(text).system()

    with pytest.raises(native_AuthoringError, match="takes a value reference and only optional"):
        dryv.Operation(input=Invalid)


def test_property_metadata_builders_do_not_mutate_their_source() -> None:
    original = dryv.Property.string()
    explained = original.notes("note", "Note for the derived declaration")
    group = dryv.Group("metadatacopy")
    group.property("Plain", original)
    actual = compile_ir(dryv.App("metadatacopy").groups(group).snapshot())
    assert not actual.properties.primitives["metadatacopy.Plain"].notes
    assert explained is not original
