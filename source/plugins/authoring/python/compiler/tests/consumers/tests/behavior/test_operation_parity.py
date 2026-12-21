from __future__ import annotations

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.persistence.queries import read_query as native_read_query
from dryv.author.modules.persistence.transactions import TransactionInput
from dryv.author.modules.persistence.transactions import (
    transaction_query as native_transaction_query,
)
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.author.query import Argument, Parameter, Parameters, QueryValue
from dryv.author.read import Read
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_query_parameters_predicates_order_and_pagination_match_official(tmp_path: Path) -> None:
    group = dryv.Group("reporting")
    text = group.property("Text", dryv.Property.string())
    count = group.property("Count", dryv.Property.integer())

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        name = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.name))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    class Search(Parameters):
        name = Parameter(text)
        limit = Parameter(count)
        offset = Parameter(count)

    group.read(
        "Items",
        Read(Item)
        .params(Search)
        .where(lambda row, args: (row.field(Item.name).equal(args.field(Search.name)),))
        .select(Item.name)
        .order(lambda row: (row.field(Item.name).order(),))
        .page(limit=Search.limit, offset=Search.offset, maximum=100),
    )
    actual = compile_ir(dryv.App("reporting").groups(group).stores(Database).snapshot())

    official = native_dryv.group("reporting")
    values = official.properties(
        {"Text": native_prop.string(), "Count": native_prop.number.integer()}
    )
    models = official.schemas(
        {
            "Item": native_schema({"name": native_field(values.Text)})
            .role("entity")
            .facets(storage=native_storage("items").primary_key("name"))
        }
    )
    query = native_read_query(models.Item).params(
        {"name": values.Text, "limit": values.Count, "offset": values.Count}
    )
    query.where(lambda row, args: (row.column(models.Item.field("name")).eq(args["name"]),))
    query.select(lambda row: {"name": row.column(models.Item.field("name"))})
    query.order_by(lambda row: (row.column(models.Item.field("name")).order("asc"),))
    query.page(limit="limit", offset="offset", max_limit=100)
    official.queries({"Items": query})
    official.facets(storage_store="main")
    expected = compile_ir(
        native_dryv.app("reporting").groups(official).stores({"main": native_store()}).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "query"))


def test_query_symbols_cannot_escape_callbacks_or_cross_parameter_owners() -> None:
    group = dryv.Group("scope")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    class Search(Parameters):
        name = Parameter(text)

    class Other(Parameters):
        name = Parameter(text)

    read = Read(Item).most(100).params(Search)
    with pytest.raises(native_AuthoringError, match="different declaration"):
        read.where(lambda row, args: (row.field(Item.name).equal(args.field(Other.name)),))
    symbols: list[tuple[QueryValue[str], Argument[str]]] = []

    def remember(row: dryv.Row, args: dryv.Arguments) -> tuple[dryv.Predicate, ...]:
        symbols.append((row.field(Item.name), args.field(Search.name)))
        return ()

    read.where(remember)
    with pytest.raises(native_AuthoringError, match="escaped"):
        symbols[0][0].equal(symbols[0][1])


def test_transaction_scalar_operation_results_match_official_sdk() -> None:
    group = dryv.Group("scalarflow")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Key")
    class Key(dryv.Schema):
        id = dryv.Field(text)

    endpoint = group.operation(
        "Provide",
        dryv.Operation(output=text).effects(reads=True, transaction=dryv.Participation.PARTICIPANT),
    )

    def steps(tx: dryv.Transaction[Key]) -> dryv.Result[Key]:
        result = tx.call("get", endpoint)
        return dryv.result(Key, dryv.bind(Key.id, result))

    group.transaction("Plan", input=Key, output=Key, steps=steps)
    actual = compile_ir(
        dryv.App("scalarflow").groups(group).stores(Database).provides(endpoint).snapshot()
    )
    official = native_dryv.group("scalarflow").facets(storage_store="main")
    values = official.properties({"Text": native_prop.string()})
    schemas = official.schemas({"Key": native_schema({"id": native_field(values.Text)})})
    operations = official.operations(
        {
            "Provide": native_operation()
            .outputs(values.Text)
            .effects(reads=("main",), transaction="participant")
        }
    )

    from dryv.author.modules.persistence.transactions import TransactionBuilder

    def build(tx: TransactionBuilder) -> TransactionInput:
        return {"id": tx.call("get", operations.Provide, {})}

    official.queries(
        {
            "Plan": native_transaction_query(store="main")
            .input(schemas.Key)
            .output(schemas.Key)
            .steps(build)
        }
    )
    expected = compile_ir(
        native_dryv.app("scalarflow")
        .groups(official)
        .stores({"main": native_store()})
        .provides(operations.Provide)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_query_capability_defaults_expand_against_typed_targets(tmp_path: Path) -> None:
    from dryv.author.find import ALL, PREFIX

    group = dryv.Group("querycapability")
    text = group.property("Text", dryv.Property.string())
    number = group.property("Number", dryv.Property.integer())
    flag = group.property("Flag", dryv.Property.boolean())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text).find(filter=(PREFIX,), sort=True, search=True)
        amount = dryv.Field(number).find(filter=ALL, sort=True)
        enabled = dryv.Field(flag).find(filter=ALL)
        optional = dryv.Field(text).nullable().optional().find(filter=ALL)

    actual = compile_ir(dryv.App("querycapability").groups(group).snapshot())
    expected = typescript_example(tmp_path, "querycapability")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert actual.schemas["querycapability.Item"].fields["name"].find is not None


def test_operation_read_bindings_use_typed_parameters_and_contexts(tmp_path: Path) -> None:
    group = dryv.Group("readbinding")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        name = dryv.Field(text)
        workspace = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.name))

    class Input(dryv.Input):
        name = dryv.Field(text)

    class Search(dryv.Parameters):
        name = dryv.Parameter(text)
        workspace = dryv.Parameter(text)

    class Member(dryv.Context):
        workspace = dryv.slot(text)

    member = group.policy("Member", provides=Member)
    missing = group.failure("Missing", "ITEM_MISSING")
    by_name = group.read(
        "ByName",
        dryv.Read(Item)
        .params(Search)
        .where(
            lambda row, args: (
                row.field(Item.name).equal(args.field(Search.name)),
                row.field(Item.workspace).equal(args.field(Search.workspace)),
            ),
        )
        .select(Item.name, Item.workspace)
        .zero_or_one(),
    )

    @group.schema("ItemResult", query=by_name)
    class ItemResult(dryv.Schema):
        pass

    operation = dryv.Operation(input=Input, output=ItemResult).requires(member).failures(missing)
    operation.query(
        by_name,
        dryv.bind(Search.name, operation.input.field(Input.name)),
        dryv.bind(Search.workspace, member.field(Member.workspace)),
        missing=missing,
    )
    endpoint = group.feature("Reads").operation("Get", operation)
    actual = compile_ir(
        dryv.App("readbinding")
        .groups(group)
        .stores(Database)
        .provides(endpoint)
        .access(StoreAccess(read=True))
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "readbinding")
    )
    assert operation.raw.to_state().inputs[0].name == "name"
    assert operation.raw.to_state().effects is None


def test_read_bindings_validate_ownership_completeness_and_recovery() -> None:
    group = dryv.Group("bindingchecks")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Record")
    class Record(dryv.Schema):
        name = dryv.Field(text)

    class Search(dryv.Parameters):
        name = dryv.Parameter(text)
        optional = dryv.Parameter(text, optional=True)

    class OtherSearch(dryv.Parameters):
        name = dryv.Parameter(text)

    read = group.read("Lookup", dryv.Read(Record).most(100).params(Search).select(Record.name))
    owner = dryv.Operation(input=Record, output=Record)
    other = dryv.Operation(input=Record)
    binding = dryv.bind(Search.name, owner.input.field(Record.name))
    with pytest.raises(dryv.AuthoringError, match="Missing read parameter"):
        owner.query(read)
    with pytest.raises(dryv.AuthoringError, match="Duplicate read parameter"):
        owner.query(read, binding, binding)
    with pytest.raises(dryv.AuthoringError, match="different read"):
        owner.query(read, dryv.bind(OtherSearch.name, owner.input.field(Record.name)))
    with pytest.raises(dryv.AuthoringError, match="different operation"):
        owner.query(read, dryv.bind(Search.name, other.input.field(Record.name)))
    assert owner.raw.to_state().query is None
    owner.query(read, binding)
    assert owner.raw.to_state().query is not None
    assert owner.raw.to_state().access.policies == ()
    assert owner.raw.to_state().effects is None

    class Member(dryv.Context):
        name = dryv.slot(text)

    class OtherMember(dryv.Context):
        name = dryv.slot(text)

    policy = group.policy("Member", provides=Member)
    with pytest.raises(dryv.AuthoringError, match="different context"):
        policy.field(OtherMember.name)


def test_query_derived_classes_do_not_silently_discard_declared_fields() -> None:
    group = dryv.Group("derivedchecks")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    read = group.read("Names", dryv.Read(Item).most(100).select(Item.name))
    with pytest.raises(dryv.AuthoringError, match="without authored fields"):

        @group.schema("Wrong", query=read)
        class Wrong(dryv.Schema):
            name = dryv.Field(text)

    @group.schema("Valid", query=read)
    class Valid(dryv.Schema):
        pass

    from dryv.author.contracts import SchemaState

    state = next(
        item.state
        for item in dryv.App("derivedchecks").groups(group).snapshot().declarations
        if item.name == "Valid"
    )
    assert isinstance(state, SchemaState)
    assert state.from_query is not None and not state.fields


def test_array_operation_outputs_preserve_direction_and_canonical_meaning(tmp_path: Path) -> None:
    from dryv.author.http import Http

    group = dryv.Group("arrayoutputs")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    endpoints = group.feature("Endpoints")
    listed = endpoints.operation("List", dryv.Operation(output=Item, array=True))
    codes = endpoints.operation("Codes", dryv.Operation(output=text, array=True))
    listed.facets(dryv.OperationFacets(http=Http.get("/items").res(200)))
    codes.facets(dryv.OperationFacets(http=Http.get("/codes").res(200)))
    app = dryv.App("arrayoutputs").groups(group).provides(listed, codes)
    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "arrayoutputs")
    )
    assert actual.operations["arrayoutputs.List"].output is not None
    assert actual.operations["arrayoutputs.Codes"].output is not None


def test_transaction_calls_carry_array_results_without_placeholder_schemas(tmp_path: Path) -> None:
    domain = dryv.Group("arrayflow")
    text = domain.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Request")
    class Request(dryv.Schema):
        name = dryv.Field(text)

    @domain.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    @domain.schema("Batch")
    class Batch(dryv.Schema):
        items = dryv.Field(Item).array()
        codes = dryv.Field(text).array()

    listed = domain.operation(
        "List",
        dryv.Operation(output=Item, array=True).effects(
            reads=True,
            transaction=dryv.Participation.PARTICIPANT,
        ),
    )
    codes = domain.operation(
        "Codes",
        dryv.Operation(output=text, array=True).effects(
            reads=True,
            transaction=dryv.Participation.PARTICIPANT,
        ),
    )

    def steps(tx: dryv.Transaction[Request]) -> dryv.Result[Batch]:
        items = tx.call("items", listed)
        values = tx.call("codes", codes)
        return dryv.result(Batch, dryv.bind(Batch.items, items), dryv.bind(Batch.codes, values))

    domain.transaction("Collect", input=Request, output=Batch, steps=steps)
    actual = compile_ir(
        dryv.App("arrayflow")
        .groups(domain)
        .stores(Database)
        .provides(listed, codes)
        .access(StoreAccess(read=True))
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "arrayflow")
    )
    assert set(actual.schemas) == {"arrayflow.Request", "arrayflow.Item", "arrayflow.Batch"}


def test_query_paging_in_lists_and_dynamic_inputs_match_typescript(tmp_path: Path) -> None:
    group = dryv.Group("paging")
    Text = group.property("Text", dryv.Property.string())
    Count = group.property("Count", dryv.Property.integer())

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        name = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.name))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    class Search(dryv.Parameters):
        names = dryv.Parameter(Text, optional=True, array=True)
        sort = dryv.Parameter(Text, optional=True)
        page = dryv.Parameter(Count, optional=True)
        size = dryv.Parameter(Count, optional=True)

    group.read(
        "Items",
        dryv.Read(Item)
        .params(Search)
        .where(lambda row, args: (row.field(Item.name).is_in(args.field(Search.names)),))
        .select(Item.name)
        .order(lambda row: (row.field(Item.name).order(),))
        .pages(page=Search.page, size=Search.size, maximum=100, default=20)
        .dynamic(sort=(Search.sort, (Item.name,))),
    )
    actual = compile_ir(dryv.App("paging").groups(group).stores(Database).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "querypaging")
    )
