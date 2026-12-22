from __future__ import annotations

from dataclasses import replace

import pytest
from dryv.author.modules.behavior.behavior import body as body
from dryv.author.modules.behavior.behavior import http as http
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import policy as policy
from dryv.author.modules.behavior.behavior import query as query_param
from dryv.author.modules.behavior.expressions import expression as expression
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.persistence.queries import read_query as read_query
from dryv.author.modules.persistence.transactions import TransactionInput
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import projection as projection
from dryv.author.modules.schema.schemas import schema as schema
from dryv.author.modules.schema.schemas import schema_from_query as schema_from_query
from dryv.author.modules.schema.schemas import storage as storage
from dryv.author.modules.schema.schemas import unknown as unknown
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from dryv.compiler.modules.lowering import AuthoringValidationError, compile_document, compile_ir
from support.compilation import _cart_app, _compile_typescript


def test_named_read_compiles_to_query_schema_and_operation() -> None:
    reference = dryv.group("reference")
    reads = reference.feature("Reads")
    values = reference.properties({"Code": prop.string()})
    models = reference.schemas(
        {
            "Scheme": schema({"code": field(values.Code)})
            .role("entity")
            .facets(storage=storage("schemes").primary_key("code")),
        }
    )
    query = reads.queries(
        {
            "ByCode": read_query(models.Scheme)
            .most(100)
            .params({"prefix": values.Code})
            .where(
                lambda row, args: [
                    row.column(models.Scheme.field("code")).compare("starts-with", args["prefix"])
                ]
            )
            .select(lambda row: {"code": row.column(models.Scheme.field("code"))})
        }
    )
    result = reads.schemas({"SchemeRow": schema_from_query(query.ByCode)})
    op = operation().inputs(prefix=values.Code).output_array(result.SchemeRow)
    op.query(query.ByCode, parameters={"prefix": op.input(0)})
    op.facets(
        http=http("GET", "/schemes").input(op.input(0), query_param("prefix")).output(op.output(0))
    )
    bound = reads.operation("ListSchemes", op)

    ir = compile_ir(dryv.app("reference-api").groups(reference).provides(bound).snapshot())
    assert ir.schemas["reference.SchemeRow"].from_query is not None
    assert isinstance(ir.queries["reference.ByCode"], Query)
    assert ir.queries["reference.ByCode"].cardinality == "many"
    assert ir.operations["reference.ListSchemes"].query is not None
    assert ir.operations["reference.ListSchemes"].output is not None
    assert semantic_ir_digest(ir) == semantic_ir_digest(_compile_typescript("query-parity"))


def test_projection_selection_resolves_into_canonical_fields() -> None:
    core = dryv.group("core")
    values = core.properties({"Id": prop.string.uuid(), "Name": prop.string()})
    models = core.schemas(
        {
            "User": schema({"id": field(values.Id).system(), "name": field(values.Name)}).facets(
                storage=storage("users").primary_key("id")
            )
        }
    )
    core.schemas({"CreateUser": schema().projection(projection(models.User).create())})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    projected = ir.schemas["core.CreateUser"].projection
    assert projected is not None
    assert set(projected.fields) == {"name"}


def test_projection_purposes_apply_the_field_and_policy_matrix() -> None:
    core = dryv.group("core")
    values = core.properties({"Id": prop.string.uuid(), "Text": prop.string()})
    policies = core.policies({"ReadName": policy().custom(), "WriteName": policy().custom()})
    models = core.schemas(
        {
            "User": schema(
                {
                    "id": field(values.Id).system(),
                    "slug": field(values.Text).fixed(),
                    "tenant": field(values.Text).context(),
                    "status": field(values.Text).transition(),
                    "name": field(values.Text)
                    .policy(read=policies.ReadName, write=policies.WriteName)
                    .find(filter=["contains"]),
                    "secret": field(values.Text).sensitive(),
                    "plain": field(values.Text),
                }
            )
        }
    )
    core.schemas(
        {
            "UserRead": schema().projection(
                projection(models.User).read().policies(policies.ReadName)
            ),
            "UserCreate": schema().projection(
                projection(models.User).create().policies(policies.WriteName)
            ),
            "UserEdit": schema().projection(
                projection(models.User).edit().policies(policies.WriteName)
            ),
            "UserQuery": schema().projection(
                projection(models.User).find().policies(policies.ReadName)
            ),
        }
    )

    ir = compile_ir(dryv.app("projection-matrix").groups(core).snapshot())

    expected = {
        "core.UserRead": {"id", "name", "plain", "slug", "status", "tenant"},
        "core.UserCreate": {"name", "plain", "slug"},
        "core.UserEdit": {"name", "plain"},
        "core.UserQuery": {"name"},
    }
    for schema_name, fields in expected.items():
        resolved = ir.schemas[schema_name].projection
        assert resolved is not None
        assert set(resolved.fields) == fields


def test_compiled_operation_roles_are_checked_against_projection_purposes() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    shapes = core.schemas(
        {
            "UserCreate": schema().projection(projection(models.User).create()),
            "UserRead": schema().projection(projection(models.User).read()),
        }
    )
    core.operations(
        {
            "ValidCreate": operation()
            .role("create")
            .inputs(body=shapes.UserCreate)
            .outputs(user=shapes.UserRead),
            "InvalidCreate": operation().role("create").inputs(body=shapes.UserRead),
        }
    )

    with pytest.raises(
        AuthoringValidationError,
        match=r"ir\.operation\.projection_purpose_incompatible",
    ):
        compile_ir(dryv.app("operation-projection-purpose").groups(core).snapshot())


def test_intrinsic_fields_compile_without_refs() -> None:
    core = dryv.group("core")
    core.schemas({"Payload": schema({"data": field(unknown()).optional()})})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    assert ir.schemas["core.Payload"].fields["data"].kind == "unknown"


def test_schema_invariants_compile_and_validate() -> None:
    ir = compile_ir(_cart_app("quantity"))

    invariant = (ir.schemas["commerce.CartItem"].invariants or [])[0]
    assert invariant.name == "quantityPositive"
    assert invariant.rule.ref == "#/expressions/commerce.QuantityPositive"
    assert invariant.message == "Quantity must be positive"


def test_storage_namespace_group_default_and_money_units_compile() -> None:
    commerce = dryv.group("commerce").facets(storage_namespace="commerce")
    props = commerce.properties(
        {
            "Cents": prop.number.money(minor_units=True, currency="KES"),
            "Price": prop.number.money(precision=12, scale=2),
        }
    )
    commerce.schemas(
        {
            "CartItem": schema({"unitPrice": field(props.Cents)}).facets(
                storage=storage("cart_items").namespace("orders")
            )
        }
    )

    ir = compile_ir(dryv.app("shop").groups(commerce).snapshot())

    group_facets = ir.groups["commerce"].facets
    assert group_facets is not None and group_facets.storage is not None
    assert group_facets.storage.namespace == "commerce"
    cents = ir.properties.primitives["commerce.Cents"]
    assert cents.model_dump(exclude_none=True)["minor_units"] is True
    item_facets = ir.schemas["commerce.CartItem"].facets
    assert item_facets is not None and item_facets.storage is not None
    assert item_facets.storage.namespace == "orders"


def test_storage_index_predicate_compiles_to_expression_reference() -> None:
    commerce = dryv.group("commerce")
    props = commerce.properties({"Status": prop.string()})
    rules = commerce.expressions(
        {
            "Active": expression.equal(
                expression.context("value", "status"), expression.value("active")
            )
        }
    )
    commerce.schemas(
        {
            "Subscription": schema({"status": field(props.Status)}).facets(
                storage=storage("subscriptions").indexes(
                    {"fields": ["status"], "unique": True, "where": rules.Active},
                    {"fields": ["status"], "method": "gist"},
                )
            )
        }
    )

    ir = compile_ir(dryv.app("shop").groups(commerce).snapshot())
    facets = ir.schemas["commerce.Subscription"].facets
    assert facets is not None and facets.storage is not None
    indexes = facets.storage.indexes
    assert indexes is not None
    index = indexes[0]
    assert index.where is not None
    assert index.where.ref == "#/expressions/commerce.Active"
    assert index.method is None
    assert indexes[1].method == "gist"


def test_null_literal_index_predicate_survives_compilation() -> None:
    commerce = dryv.group("commerce")
    props = commerce.properties({"Status": prop.string()})
    rules = commerce.expressions(
        {"Current": expression.equal(expression.context("value", "status"), expression.value(None))}
    )
    commerce.schemas(
        {
            "Membership": schema({"status": field(props.Status).optional()}).facets(
                storage=storage("memberships").indexes(
                    {"fields": ["status"], "unique": True, "where": rules.Current}
                )
            )
        }
    )
    state = dryv.app("shop").groups(commerce).snapshot()

    # The comparison keeps an explicit null side; it is a value, not an omitted attribute.
    expressions = compile_document(state)["expressions"]
    assert isinstance(expressions, dict)
    current = expressions["commerce.Current"]
    assert isinstance(current, dict)
    node = current["value"]
    assert isinstance(node, dict)
    assert node["right"] == {"value": None}
    assert compile_ir(state).expressions["commerce.Current"]


def test_storage_descriptions_reach_canonical_ir() -> None:
    from dryv.author.modules.composition.composition import store as store

    domain = dryv.group("domain")
    props = domain.properties({"Id": prop.string.uuid(), "Name": prop.string()})
    models = domain.schemas(
        {
            "Customer": schema(
                {"id": field(props.Id), "name": field(props.Name).description("Customer's label")}
            )
            .description("Customers")
            .role("entity")
            .facets(
                storage=storage("customers")
                .store("main")
                .namespace("domain")
                .primary_key("id")
                .indexes({"fields": ["name"], "description": "Find names"})
            )
        }
    )
    domain.schemas(
        {
            "Order": schema(
                {
                    "id": field(props.Id),
                    "customerId": field(props.Id).relation(
                        target=lambda: models.Customer.field("id"),
                        cardinality="many-to-one",
                        description="Order owner",
                    ),
                }
            )
            .role("entity")
            .facets(storage=storage("orders").store("main").namespace("domain").primary_key("id"))
        }
    )
    ir = compile_ir(
        dryv.app("proof")
        .stores({"main": store(namespace_descriptions={"domain": "Domain's records"})})
        .groups(domain)
        .snapshot()
    )
    assert ir.stores["main"].namespace_descriptions == {"domain": "Domain's records"}
    customer = ir.schemas["domain.Customer"]
    assert customer.description == "Customers"
    assert customer.fields["name"].description == "Customer's label"
    assert customer.facets is not None and customer.facets.storage is not None
    assert customer.facets.storage.indexes is not None
    assert customer.facets.storage.indexes[0].description == "Find names"
    relation = ir.schemas["domain.Order"].fields["customerId"].relation
    assert relation is not None and relation.description == "Order owner"


def test_partitioning_authors_canonical_storage_facets() -> None:
    from dryv.author.modules.composition.composition import store as store
    from dryv.author.modules.persistence.partitioning import partition_series as partition_series
    from dryv.author.modules.persistence.partitioning import partitioning as partitioning

    records = dryv.group("records")
    props = records.properties({"Id": prop.string.uuid(), "Day": prop.temporal.date()})
    records.schemas(
        {
            "Capture": schema({"id": field(props.Id), "day": field(props.Day)})
            .role("entity")
            .facets(
                storage=storage("captures")
                .namespace("records")
                .store("main")
                .primary_key("id", "day")
                .partitioning(
                    partitioning(
                        strategy="range",
                        keys=["day"],
                        series=partition_series(
                            start="2026-01-01",
                            end="2027-01-01",
                            unit="month",
                            name="captures_{year}_{month}",
                        ),
                    )
                )
            )
        }
    )
    ir = compile_ir(dryv.app("proof").stores({"main": store()}).groups(records).snapshot())
    capture = ir.schemas["records.Capture"]
    assert capture.facets is not None and capture.facets.storage is not None
    layout = capture.facets.storage.partitioning
    assert layout is not None and layout.keys == ["day"] and layout.series is not None
    assert layout.series.name == "captures_{year}_{month}"


def test_named_composite_constraints_and_descriptions_compile() -> None:
    from dryv.author.modules.composition.composition import store as store

    records = dryv.group("records")
    props = records.properties({"Id": prop.string.uuid(), "Country": prop.string()})
    parent = records.schemas(
        {
            "Parent": schema({"id": field(props.Id), "country": field(props.Country)})
            .role("entity")
            .facets(
                storage=storage("parents")
                .store("main")
                .namespace("records")
                .primary_key("id", "country")
            )
        }
    )
    records.schemas(
        {
            "Child": schema(
                {
                    "id": field(props.Id),
                    "parentId": field(props.Id).relation(
                        target=lambda: parent.Parent.field("id"), cardinality="many-to-one"
                    ),
                    "country": field(props.Country),
                }
            )
            .role("entity")
            .facets(
                storage=storage("children")
                .store("main")
                .namespace("records")
                .primary_key("id")
                .references(
                    "SameCountry",
                    fields=["parentId", "country"],
                    target=parent.Parent,
                    target_fields=["id", "country"],
                    description="Parent belongs to the same country",
                )
            )
        }
    )
    ir = compile_ir(dryv.app("proof").stores({"main": store()}).groups(records).snapshot())
    child = ir.schemas["records.Child"]
    assert (
        child.facets is not None
        and child.facets.storage is not None
        and child.facets.storage.constraints is not None
    )
    assert child.facets.storage.constraints[0].target_fields == ["id", "country"]
    assert child.facets.storage.constraints[0].description == "Parent belongs to the same country"


def test_transaction_input_field_named_state_is_business_data() -> None:
    from dryv.author.modules.composition.composition import store as store
    from dryv.author.modules.persistence.persistence import assign as assign
    from dryv.author.modules.persistence.persistence import from_input as from_input
    from dryv.author.modules.persistence.persistence import mutation as mutation
    from dryv.author.modules.persistence.transactions import TransactionBuilder
    from dryv.author.modules.persistence.transactions import transaction_query as transaction_query
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery

    group = dryv.group("names")
    props = group.properties({"Text": prop.string()})
    models = group.schemas(
        {
            "Input": schema({"state": field(props.Text)}),
            "Output": schema({"id": field(props.Text)}),
            "Item": schema({"id": field(props.Text)})
            .role("entity")
            .facets(storage=storage("items").store("main").primary_key("id")),
        }
    )
    create = operation().role("create").inputs(id=props.Text)
    create.mutation(
        mutation.create(models.Item).set(
            assign(models.Item.field("id"), from_input(create.input(0)))
        )
    )
    calls = group.operations({"Create": create})

    def body(tx: TransactionBuilder) -> TransactionInput:
        tx.call("created", calls.Create, {"id": tx.input.state})
        return {"id": tx.input.state}

    queries = group.queries(
        {
            "WriteState": transaction_query(store="main")
            .input(models.Input)
            .output(models.Output)
            .steps(body)
        }
    )
    group.operations(
        {"Write": operation().inputs(models.Input).outputs(models.Output).query(queries.WriteState)}
    )
    ir = compile_ir(dryv.app("proof").groups(group).stores({"main": store()}).snapshot())
    query = ir.queries["names.WriteState"]
    assert isinstance(query, TransactionQuery)
    assert query.result.fields["id"].path == ["state"]


def test_portable_query_rules_computed_fields_and_hook_bindings_compile() -> None:
    from dryv.author.modules.composition.composition import store as store
    from dryv.author.modules.schema.schemas import change_binding as change_binding

    group = dryv.group("portable")
    props = group.properties({"Text": prop.string(), "Flag": prop.boolean()})
    calls = group.operations({"Audit": operation().inputs(id=props.Text)})
    declaration = (
        schema({"id": field(props.Text)})
        .role("entity")
        .facets(
            storage=storage("items")
            .store("main")
            .namespace("business")
            .primary_key("id")
            .hook(
                "Audit",
                event="insert",
                timing="after-commit",
                coverage="all-writes",
                operation=calls.Audit,
                inputs={"id": change_binding("current", "id")},
            )
        )
    )
    models = group.schemas({"Item": declaration})
    rules = group.expressions({"Matches": expression.value(True)})
    group.queries(
        {
            "Rows": read_query(models.Item)
            .rules(rules.Matches)
            .select(
                lambda row: {
                    "id": row.column(models.Item.field("id")),
                    "matches": row.compute(rules.Matches, props.Flag),
                }
            )
        }
    )
    document = compile_document(
        dryv.app("portable").groups(group).stores({"main": store()}).snapshot()
    )
    ir = DryvIR.model_validate(document)
    query = ir.queries["portable.Rows"]
    assert isinstance(query, Query)
    assert query.rules[0].ref == "#/expressions/portable.Matches"
    item = ir.schemas["portable.Item"]
    assert item.facets is not None and item.facets.storage is not None
    assert item.facets.storage.hooks[0].inputs["id"].path == ["id"]


def test_null_equal_unique_index_authoring() -> None:
    group = dryv.group("nulls")
    p = group.properties({"Text": prop.string()})
    group.schemas(
        {
            "Node": schema({"key": field(p.Text).nullable()})
            .tags("guard:area")
            .facets(
                storage=storage("nodes")
                .indexes({"fields": ["key"], "unique": True})
                .nulls_not_distinct()
            )
        }
    )
    ir = compile_ir(dryv.app("proof").groups(group).snapshot())
    model = ir.schemas["nulls.Node"]
    assert model.tags == ["guard:area"]
    assert model.facets is not None and model.facets.storage is not None
    assert model.facets.storage.indexes is not None
    assert model.facets.storage.indexes[0].nulls_not_distinct is True


def test_index_options_and_geography_compile_to_the_contract() -> None:
    from dryv.author.modules.schema.schemas import geometry as geometry

    group = dryv.group("places")
    values = group.properties({"Name": prop.string()})
    group.schemas(
        {
            "Place": schema(
                {
                    "name": field(values.Name),
                    "area": field(geometry(shape="point", srid=4326, geography=True)),
                }
            ).facets(
                storage=storage("places")
                .primary_key("name")
                .indexes(
                    {"fields": ["name"], "operator_class": "text_pattern_ops"},
                    {"fields": ["name"], "method": "gin", "text_search": "english"},
                )
            )
        }
    )
    ir = compile_ir(dryv.app("places").groups(group).snapshot())
    place = ir.schemas["places.Place"]
    assert place.facets is not None and place.facets.storage is not None
    indexes = place.facets.storage.indexes or []
    assert [(i.operator_class, i.text_search) for i in indexes] == [
        ("text_pattern_ops", None),
        (None, "english"),
    ]
    area = place.fields["area"]
    assert area.geometry is not None and area.geometry.geography is True


def test_http_body_can_bind_the_complete_schema_input() -> None:
    group = dryv.group("schema-body")
    values = group.properties({"Text": prop.string()})
    request = group.schemas({"Request": schema({"title": field(values.Text)})}).Request
    create = operation().inputs(request).outputs(request)
    create.facets(
        http=http("POST", "/items").input(create.input(0), body()).output(create.output(0))
    )
    bound = group.feature("Items").operation("Create", create)
    ir = compile_ir(dryv.app("schema-body").groups(group).provides(bound).snapshot())
    compiled = ir.operations["schema-body.Create"]
    assert compiled.input is not None and compiled.input.schema_ is not None
    assert compiled.input.schema_.ref == "#/schemas/schema-body.Request"
    assert compiled.facets.http is not None
    assert compiled.facets.http.inputs[0].port.field is None


def test_explicit_schema_input_field_preserves_the_schema_contract() -> None:
    group = dryv.group("schema-field")
    values = group.properties({"Text": prop.string()})
    request = group.schemas({"Request": schema({"title": field(values.Text)})}).Request
    find = operation().inputs(request).outputs(request)
    find.facets(
        http=http("GET", "/items").input(
            replace(find.input(0), field="title"), query_param("title")
        )
    )
    ref = group.feature("Items").operation("Find", find)
    compiled = compile_ir(
        dryv.app("schema-field").groups(group).provides(ref).snapshot()
    ).operations["schema-field.Find"]
    assert compiled.input is not None and compiled.input.schema_ is not None
    assert compiled.input.schema_.ref == "#/schemas/schema-field.Request"
    assert compiled.facets.http is not None
    assert compiled.facets.http.inputs[0].port.field == "title"


def test_every_schema_with_a_field_records_its_order_even_with_one_field() -> None:
    group = dryv.group("order")
    values = group.properties({"Code": prop.string()})
    group.schemas(
        {
            "Single": schema({"code": field(values.Code)}),
            "Pair": schema({"b": field(values.Code), "a": field(values.Code)}),
        }
    )
    ir = compile_ir(dryv.app("order").groups(group).snapshot())
    by_suffix = {name.rsplit(".", 1)[-1]: item for name, item in ir.schemas.items()}
    assert by_suffix["Single"].field_order == ["code"]
    assert by_suffix["Pair"].field_order == ["b", "a"]
