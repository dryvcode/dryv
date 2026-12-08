from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from dryv.author.contracts import AuthorState
from dryv.author.modules.behavior.behavior import body as body
from dryv.author.modules.behavior.behavior import http as http
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import policy as policy
from dryv.author.modules.behavior.behavior import port as port
from dryv.author.modules.behavior.behavior import query as query_param
from dryv.author.modules.behavior.behavior import rpc as rpc
from dryv.author.modules.behavior.behavior import scope_binding as scope_binding
from dryv.author.modules.behavior.expressions import expression as expression
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.interaction.interaction import input_from as input_from
from dryv.author.modules.interaction.interaction import output_from as output_from
from dryv.author.modules.interaction.interaction import part as part
from dryv.author.modules.interaction.interaction import surface as surface
from dryv.author.modules.interaction.interaction import view as view
from dryv.author.modules.interaction.theme import theme as theme
from dryv.author.modules.interaction.theme import theme_mode as theme_mode
from dryv.author.modules.interaction.theme import token as token
from dryv.author.modules.persistence.queries import read_query as read_query
from dryv.author.modules.persistence.transactions import TransactionInput
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import projection as projection
from dryv.author.modules.schema.schemas import schema as schema
from dryv.author.modules.schema.schemas import schema_from_query as schema_from_query
from dryv.author.modules.schema.schemas import storage as storage
from dryv.author.modules.schema.schemas import unknown as unknown
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import Query, QueryComparison
from dryv.engine.contracts.semantic.interfaces.experience import CollectPart, PresentPart
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from dryv.compiler.modules.lowering import AuthoringValidationError, compile_document, compile_ir

FIXTURES = Path(__file__).parent / "fixtures"
REPOSITORY = Path(__file__).resolve().parents[6]


def test_compiles_owned_declarations_with_group_and_feature() -> None:
    users = dryv.group("users")
    accounts = users.feature("Accounts")
    ids = accounts.properties({"Id": prop.string.uuid()})
    accounts.schemas({"User": schema({"id": field(ids.Id).system()})})
    users.schemas({"Audit": schema({"id": field(ids.Id)})})

    ir = compile_ir(dryv.app("test").groups(users).snapshot())

    user = ir.schemas["users.User"]
    assert user.group.ref == "#/groups/users"
    assert user.feature is not None and user.feature.ref == "#/features/users.Accounts"
    assert ir.schemas["users.Audit"].feature is None
    assert ir.features["users.Accounts"].group.ref == "#/groups/users"
    assert ir.properties.primitives["users.Id"].feature is not None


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
            .params({"prefix": values.Code})
            .where(
                lambda row, args: [
                    row.column(models.Scheme.field("code")).compare("prefix", args["prefix"])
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


def test_an_rpc_facet_compiles_validates_and_matches_the_typescript_author() -> None:
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    files = dryv.group("files")
    sync = files.feature("Sync")
    values = files.properties({"Id": prop.string.uuid()})
    models = files.schemas({"File": schema({"id": field(values.Id)}).role("entity")})
    push = operation().inputs(id=values.Id).outputs(models.File).facets(rpc=rpc())
    pull = operation().inputs(id=values.Id).outputs(models.File).facets(rpc=rpc("files.fetch"))
    sync.operations({"Push": push, "Pull": pull})

    ir = compile_ir(dryv.app("rpc-parity").groups(files).snapshot())
    assert ir.operations["files.Push"].facets.rpc is not None
    assert ir.operations["files.Push"].facets.rpc.method is None
    assert ir.operations["files.Pull"].facets.rpc is not None
    assert ir.operations["files.Pull"].facets.rpc.method == "files.fetch"
    assert validate_runtime_ir(ir).valid
    assert semantic_ir_digest(ir) == semantic_ir_digest(_compile_typescript("rpc-parity"))


def test_query_star_expands_to_every_supported_operator_for_usage() -> None:
    core = dryv.group("core")
    values = core.properties({"Count": prop.number.integer()})
    core.schemas({"Item": schema({"count": field(values.Count).optional().query(filter="*")})})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    query = ir.schemas["core.Item"].fields["count"].query
    assert query is not None and query.filter is not None
    assert "greater-than" in query.filter
    assert "exists" in query.filter
    assert list(query.filter) == sorted(query.filter)


def test_operation_scope_lowers_policy_values_and_omits_unscoped_operations() -> None:
    core = dryv.group("core")
    values = core.properties({"Id": prop.string.uuid(), "Text": prop.string()})
    models = core.schemas(
        {
            "User": schema({"id": field(values.Id), "tenant": field(values.Text)}).facets(
                storage=storage("users")
            ),
        }
    )
    policies = core.policies(
        {"CurrentTenant": policy().provides({"id": values.Id, "tenant": values.Text})}
    )
    scoped = (
        operation()
        .role("detail")
        .inputs(id=values.Id)
        .outputs(models.User)
        .requires(policies.CurrentTenant)
        .scope(
            scope_binding(models.User.field("tenant"), policies.CurrentTenant, "tenant"),
            scope_binding(models.User.field("id"), policies.CurrentTenant, "id"),
        )
    )
    unscoped = operation()
    core.operations({"GetUser": scoped, "Refresh": unscoped})

    ir = compile_ir(dryv.app("scope-parity").groups(core).snapshot())

    scope = ir.operations["core.GetUser"].scope
    assert scope is not None
    bindings = scope.bindings
    assert [(item.target.field, item.source.name) for item in bindings] == [
        ("id", "id"),
        ("tenant", "tenant"),
    ]
    assert bindings[0].target.ref == "#/schemas/core.User"
    assert bindings[0].source.policy.ref == "#/policies/core.CurrentTenant"
    assert ir.operations["core.Refresh"].scope is None


def test_python_and_typescript_authors_compile_operation_scope_to_the_same_ir() -> None:
    python_group = dryv.group("orders")
    values = python_group.properties({"Id": prop.string.uuid(), "TenantId": prop.string.uuid()})
    models = python_group.schemas(
        {
            "Order": schema({"id": field(values.Id), "tenantId": field(values.TenantId)}).facets(
                storage=storage("orders")
            )
        }
    )
    policies = python_group.policies(
        {"CurrentScope": policy().provides({"id": values.Id, "tenantId": values.TenantId})}
    )
    scoped = (
        operation()
        .role("list")
        .inputs(order=models.Order)
        .outputs(models.Order)
        .requires(policies.CurrentScope)
        .scope(
            scope_binding(models.Order.field("tenantId"), policies.CurrentScope, "tenantId"),
            scope_binding(models.Order.field("id"), policies.CurrentScope, "id"),
        )
    )
    python_group.operations({"ListOrders": scoped, "Refresh": operation()})
    python_ir = compile_ir(dryv.app("operation-scope-parity").groups(python_group).snapshot())

    assert semantic_ir_digest(python_ir) == semantic_ir_digest(
        _compile_typescript("operation-scope-parity")
    )


def _compile_typescript(fixture: str) -> DryvIR:
    if shutil.which("bun") is None:
        pytest.skip("bun is required to compare the TypeScript Author")
    compiler_root = REPOSITORY / "source/plugins/authoring/typescript/compiler"
    compiler = compiler_root / "bin/dryv-ts.ts"
    request = {
        "type": "compile-request",
        "session_id": "scope-parity",
        "entrypoint": f"tests/fixtures/{fixture}.ts",
        "protocol_versions": ["dryv.authoring/v1alpha1"],
        "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        "batch_size": 64,
    }
    completed = subprocess.run(
        ["bun", str(compiler), "stdio"],
        cwd=compiler_root,
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    manager = AuthoringIngestionManager()
    for frame in completed.stdout.splitlines():
        if frame.strip():
            manager.ingest_frame("scope-parity", "build", frame)
    return manager.finalize("scope-parity", "build").document


def test_rejects_query_operator_unsupported_by_target() -> None:
    core = dryv.group("core")
    values = core.properties({"Flag": prop.boolean()})
    core.schemas({"Item": schema({"flag": field(values.Flag).query(filter=["starts_with"])})})

    with pytest.raises(AuthoringValidationError, match="starts-with"):
        compile_ir(dryv.app("test").groups(core).snapshot())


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
    policies = core.policies({"ReadName": policy(), "WriteName": policy()})
    models = core.schemas(
        {
            "User": schema(
                {
                    "id": field(values.Id).system(),
                    "slug": field(values.Text).create_only(),
                    "tenant": field(values.Text).context(),
                    "status": field(values.Text).transition(),
                    "name": field(values.Text)
                    .policy(read=policies.ReadName, write=policies.WriteName)
                    .query(filter=["contains"]),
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
                projection(models.User).query().policies(policies.ReadName)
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


def test_projection_requires_an_explicit_purpose() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    core.schemas({"UserShape": schema().projection(projection(models.User))})

    with pytest.raises(ValueError, match="projection purpose must be selected explicitly"):
        dryv.app("missing-purpose").groups(core).snapshot()


def test_custom_projection_requires_an_explicit_pick() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    core.schemas({"UserShape": schema().projection(projection(models.User).custom())})

    with pytest.raises(
        AuthoringValidationError,
        match="custom projection requires an explicit non-empty pick selection",
    ):
        compile_ir(dryv.app("custom-selection").groups(core).snapshot())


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


def test_portable_experience_lowers_to_canonical_runtime_ir() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    create_user = operation().inputs(port("body", models.User)).outputs(user=models.User)
    open_create = operation()
    operations = core.operations({"CreateUser": create_user, "OpenCreate": open_create})
    surfaces = core.surfaces({"Web": surface.web()})
    create_views = core.views(
        {
            "Create": view()
            .parts({"form": part.collect(input_from(create_user.input(0))).flow("overlay")})
            .presentation("web", surfaces.Web)
        }
    )
    list_views = core.views(
        {
            "List": view()
            .parts(
                {
                    "users": part.present(output_from(create_user.output(0))).collection("table"),
                    "create": part.invoke(operations.OpenCreate).emphasis("primary"),
                }
            )
            .presentation("web", surfaces.Web, layout="master-detail", peers=[create_views.Create])
        }
    )
    themes = core.themes(
        {
            "Brand": theme(
                {
                    "ink": token.color("#10201a"),
                    "paper": token.color("#f7fbf9"),
                    "inkAlias": token.alias("color", "ink"),
                },
                {
                    "content.primary": "inkAlias",
                    "surface.background": "paper",
                },
                {"dark": theme_mode({"surface.background": "ink"}, color_scheme="dark")},
            )
        }
    )
    app = (
        dryv.app("portable-experience")
        .groups(core)
        .surfaces(surfaces.Web)
        .theme(themes.Brand)
        .destination("users", list_views.List)
        .destination("create", create_views.Create, presentation="web")
        .transition(
            "create-user",
            "users",
            "create",
            operation=operations.OpenCreate,
            kind="overlay",
        )
    )

    ir = compile_ir(app.snapshot())

    users = ir.views["core.List"].parts["users"]
    form = ir.views["core.Create"].parts["form"]
    assert isinstance(users, PresentPart) and users.collection == "table"
    assert isinstance(form, CollectPart) and form.flow == "overlay"
    assert ir.applications["portable-experience"].theme is not None
    assert ir.themes["core.Brand"].modes["dark"].color_scheme == "dark"


def test_expressions_are_owned_declarations() -> None:
    core = dryv.group("core")
    core.expressions({"Always": expression.value(True).description("Always true")})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    assert ir.expressions["core.Always"].group.ref == "#/groups/core"
    assert ir.expressions["core.Always"].description == "Always true"


def test_intrinsic_fields_compile_without_refs() -> None:
    core = dryv.group("core")
    core.schemas({"Payload": schema({"data": field(unknown()).optional()})})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    assert ir.schemas["core.Payload"].fields["data"].kind == "unknown"


def test_unregistered_reference_is_rejected() -> None:
    core = dryv.group("core")
    stray = dryv.group("stray")
    values = stray.properties({"Id": prop.string.uuid()})
    core.operations({"Get": operation().outputs(values.Id)})

    with pytest.raises(AuthoringValidationError, match="unregistered"):
        compile_ir(dryv.app("test").groups(core).snapshot())


def test_runtime_validation_rejects_invalid_default() -> None:
    core = dryv.group("core")
    values = core.properties({"Count": prop.number.integer()})
    core.schemas({"Item": schema({"count": field(values.Count).default("many")})})

    with pytest.raises(AuthoringValidationError, match="invalid"):
        compile_ir(dryv.app("test").groups(core).snapshot())


def _catalog_python() -> DryvIR:
    spec = importlib.util.spec_from_file_location("catalog_app", FIXTURES / "catalog_app.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return compile_ir(module.app.snapshot())


def test_catalog_fixture_compiles_to_the_expected_shape() -> None:
    ir = _catalog_python()

    assert len(ir.schemas) == 15
    assert len(ir.operations) == 9
    assert sorted(ir.features) == [
        "BusinessDomain.Discovery",
        "BusinessDomain.Merchant",
        "CatalogDomain.Discovery",
        "CatalogDomain.Merchant",
        "CommerceDomain.Commerce",
        "DiscoveryDomain.Discovery",
        "QueueDomain.Discovery",
        "QueueDomain.Merchant",
    ]


def test_roles_tags_named_ports_and_facets_reach_runtime_ir() -> None:
    from dryv.author.modules.behavior.behavior import http as http
    from dryv.author.modules.behavior.behavior import path as path
    from dryv.author.modules.behavior.behavior import port as port
    from dryv.author.modules.behavior.behavior import respond as respond
    from dryv.author.modules.interaction.interaction import part as part
    from dryv.author.modules.interaction.interaction import surface as surface
    from dryv.author.modules.interaction.interaction import view as view

    core = dryv.group("core")
    ids = core.properties({"Id": prop.string.uuid().tags("identity")})
    models = core.schemas({"User": schema({"id": field(ids.Id)}).role("entity")})
    get_user = operation().inputs(port("userId", ids.Id)).outputs(user=models.User)
    get_user.facets(
        http=http("GET", "/users/{id}")
        .input(get_user.input(0), path("id"))
        .output(get_user.output(0), respond(200))
    )
    # HTTP operations belong to a feature (ir.http.feature_required).
    ops = core.feature("Users").operations({"GetUser": get_user})
    surfaces = core.surfaces({"Web": surface.web().tags("public")})
    core.views(
        {
            "UserDetail": view()
            .role("detail")
            .tags("admin")
            .parts({"user": part.present(output_from(ops.GetUser.output(0))).tags("primary")})
            .presentation("web", surfaces.Web)
        }
    )

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    operation_ir = ir.operations["core.GetUser"]
    document = compile_document(dryv.app("test").groups(core).snapshot())
    operations = document["operations"]
    assert isinstance(operations, dict)
    operation_record = operations["core.GetUser"]
    assert isinstance(operation_record, dict)
    assert ir.schemas["core.User"].role == "entity"
    assert ir.properties.primitives["core.Id"].tags == ["identity"]
    assert operation_ir.input is not None
    assert operation_ir.input.fields is not None
    assert [p.name for p in operation_ir.input.fields] == ["userId"]
    assert operation_ir.output is not None
    assert operation_ir.output.value.ref == "#/schemas/core.User"
    assert "inputs" not in operation_record
    assert "outputs" not in operation_record
    input_record = operation_record["input"]
    assert isinstance(input_record, dict)
    fields = input_record["fields"]
    assert isinstance(fields, list)
    assert fields == [
        {
            "name": "userId",
            "value": {"$ref": "#/properties/primitives/core.Id"},
        }
    ]
    facets = operation_record["facets"]
    assert isinstance(facets, dict)
    http_facet = facets["http"]
    assert isinstance(http_facet, dict)
    http_inputs = http_facet["inputs"]
    assert isinstance(http_inputs, list)
    first_input = http_inputs[0]
    assert isinstance(first_input, dict)
    input_port = first_input["port"]
    assert isinstance(input_port, dict)
    assert input_port == {
        "$ref": "#/operations/core.GetUser",
        "direction": "input",
        "field": "userId",
    }
    assert operation_ir.facets.http is not None and operation_ir.facets.http.path == "/users/{id}"
    assert ir.views["core.UserDetail"].role == "detail"
    assert ir.views["core.UserDetail"].parts["user"].tags == ["primary"]
    assert ir.surfaces["core.Web"].tags == ["public"]


def _cart_app(left_path: str) -> AuthorState:
    commerce = dryv.group("commerce")
    props = commerce.properties({"Count": prop.number.integer()})
    rules = commerce.expressions(
        {
            "QuantityPositive": expression.greater_than(
                expression.context("value", left_path), expression.value(0)
            )
        }
    )
    commerce.schemas(
        {
            "CartItem": schema({"quantity": field(props.Count)}).invariant(
                "quantityPositive", rules.QuantityPositive, message="Quantity must be positive"
            )
        }
    )
    return dryv.app("shop").groups(commerce).snapshot()


def test_schema_invariants_compile_and_validate() -> None:
    ir = compile_ir(_cart_app("quantity"))

    invariant = (ir.schemas["commerce.CartItem"].invariants or [])[0]
    assert invariant.name == "quantityPositive"
    assert invariant.rule.ref == "#/expressions/commerce.QuantityPositive"
    assert invariant.message == "Quantity must be positive"


def test_schema_invariant_with_unknown_field_is_rejected() -> None:
    with pytest.raises(AuthoringValidationError, match="invariant_unresolved_field"):
        compile_ir(_cart_app("missing"))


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


def test_mutation_author_parity_and_engine_validation() -> None:
    from dryv.author.modules.persistence.persistence import assign as assign
    from dryv.author.modules.persistence.persistence import from_input as from_input
    from dryv.author.modules.persistence.persistence import generated_uuid as generated_uuid
    from dryv.author.modules.persistence.persistence import mutation as mutation
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    domain = dryv.group("domain")
    values = domain.properties({"Id": prop.string.uuid(), "Name": prop.string()})
    models = domain.schemas(
        {
            "Item": schema({"id": field(values.Id).system(), "name": field(values.Name)})
            .role("entity")
            .facets(storage=storage("items").primary_key("id"))
        }
    )
    create = operation().role("create").inputs(name=values.Name)
    create.mutation(
        mutation.create(models.Item).set(
            assign(models.Item.field("id"), generated_uuid()),
            assign(models.Item.field("name"), from_input(create.input(0))),
        )
    )
    domain.operations({"CreateItem": create})
    ir = compile_ir(dryv.app("mutation-parity").groups(domain).snapshot())
    assert semantic_ir_digest(ir) == semantic_ir_digest(_compile_typescript("mutation-parity"))
    assert validate_runtime_ir(ir).valid
    activity = ir.operations["domain.CreateItem"].mutation
    assert activity is not None
    activity.set[1] = activity.set[1].model_copy(
        update={"field": activity.set[1].field.model_copy(update={"field": "removed"})}
    )
    assert any(
        item.code == "ir.persistence.invalid" for item in validate_runtime_ir(ir).diagnostics
    )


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


def test_durable_payloads_parallel_steps_and_store_ownership_compile() -> None:
    from dryv.author.modules.behavior.behavior import event as event
    from dryv.author.modules.behavior.execution import event_input as event_input
    from dryv.author.modules.behavior.execution import event_literal as event_literal
    from dryv.author.modules.behavior.execution import event_object as event_object
    from dryv.author.modules.behavior.orchestration import fork_step as fork_step
    from dryv.author.modules.behavior.orchestration import join_step as join_step
    from dryv.author.modules.behavior.orchestration import operation_step as operation_step
    from dryv.author.modules.behavior.orchestration import wait_for as wait_for
    from dryv.author.modules.behavior.orchestration import workflow as workflow
    from dryv.author.modules.composition.composition import application as application
    from dryv.author.modules.composition.composition import store as store

    group = dryv.group("durable")
    props = group.properties({"Text": prop.string()})
    shapes = group.schemas({"Payload": schema({"value": field(props.Text)})})
    events = group.events({"Done": event().payload(shapes.Payload)})
    ops = group.operations(
        {
            "Echo": operation()
            .inputs(value=props.Text)
            .outputs(shapes.Payload)
            .emission(events.Done, event_object({"value": event_input("value")}))
        }
    )
    flow = workflow().inputs(shapes.Payload).outputs(shapes.Payload)
    left = operation_step(ops.Echo).input(0, flow.input(0).at("value"))
    right = operation_step(ops.Echo).input(0, flow.input(0).at("value"))
    join = (
        join_step("fork", "first-success")
        .outputs(shapes.Payload)
        .bind_output("left", 0, left.output(0))
        .bind_output("right", 0, right.output(0))
    )
    wait = wait_for(events.Done).correlate(("value",), flow.input(0).at("value"))
    flow.steps(
        {"fork": fork_step("join"), "left": left, "right": right, "join": join, "wait": wait}
    ).start("fork").transition("fork", "left").transition("fork", "right").transition(
        "left", "join"
    ).transition("right", "join").transition("join", "wait").bind_output(0, join.output(0))
    flows = group.workflows({"Race": flow})
    group.applications(
        {
            "Worker": application()
            .access_store("control", write=True)
            .execution("control", flows.Race)
        }
    )
    ir = compile_ir(
        dryv.app("proof")
        .groups(group)
        .stores({"control": store(execution_namespace="execution_control")})
        .snapshot()
    )
    assert ir.stores["control"].execution is not None
    assert ir.stores["control"].execution.namespace == "execution_control"
    assert ir.operations["durable.Echo"].emissions[0].payload.fields["value"].path == ["value"]
    assert ir.workflows["durable.Race"].steps["join"].kind == "join"
    assert event_literal(None).value is None


def test_transaction_query_and_compensation_authoring_lowering() -> None:
    from dryv.author.modules.behavior.orchestration import operation_step as operation_step
    from dryv.author.modules.behavior.orchestration import workflow as workflow
    from dryv.author.modules.composition.composition import store as store
    from dryv.author.modules.persistence.persistence import assign as assign
    from dryv.author.modules.persistence.persistence import from_input as from_input
    from dryv.author.modules.persistence.persistence import mutation as mutation
    from dryv.author.modules.persistence.transactions import TransactionBuilder
    from dryv.author.modules.persistence.transactions import transaction_query as transaction_query
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery

    group = dryv.group("content")
    props = group.properties({"Text": prop.string()})
    models = group.schemas(
        {
            "Item": schema({"id": field(props.Text)})
            .role("entity")
            .facets(storage=storage("items").store("main").primary_key("id")),
            "Input": schema({"id": field(props.Text)}),
        }
    )
    create = operation().role("create").inputs(id=props.Text)
    create.mutation(
        mutation.create(models.Item).set(
            assign(models.Item.field("id"), from_input(create.input(0)))
        )
    )
    calls = group.operations({"Create": create, "Undo": operation().inputs(id=props.Text)})

    def body(tx: TransactionBuilder) -> TransactionInput:
        tx.call("created", calls.Create, {"id": tx.input.id})
        return {"id": tx.input.id}

    queries = group.queries(
        {
            "Publish": transaction_query(store="main")
            .input(models.Input)
            .output(models.Input)
            .steps(body)
        }
    )
    ops = group.operations(
        {"Publish": operation().inputs(models.Input).outputs(models.Input).query(queries.Publish)}
    )
    flow = workflow().inputs(models.Input).outputs(models.Input)
    step = operation_step(ops.Publish).input(0, flow.input(0))
    step.compensate(calls.Undo).input(0, step.output(0).at("id"))
    flow.steps({"publish": step}).start("publish").bind_output(0, step.output(0)).on_failure(
        "compensate"
    )
    group.workflows({"PublishFlow": flow})
    # compile_document proves author lowering independently; Engine validity uses schema-input canonical fixture.
    document = compile_document(
        dryv.app("proof").groups(group).stores({"main": store()}).snapshot()
    )
    assert document["queries"] is not None
    parsed = DryvIR.model_validate(document)
    assert isinstance(parsed.queries["content.Publish"], TransactionQuery)
    assert parsed.workflows["content.PublishFlow"].on_failure == "compensate"
    assert semantic_ir_digest(parsed) == semantic_ir_digest(
        _compile_typescript("transaction-parity")
    )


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


def test_typescript_read_backed_guard_passes_engine_and_native_planning() -> None:
    from dryv.engine.modules.generation.persistence.capabilities import validate_native_plan
    from dryv.engine.modules.generation.persistence.planning import persistence_plan

    ir = _compile_typescript("guard")
    plan = persistence_plan(ir, "geo.GuardArea", ir.operations["geo.GuardArea"])
    validate_native_plan(plan)
    assert plan.atomic is not None
    assert [step.definition.kind for step in plan.atomic.steps] == ["call", "require"]


def test_a_constant_predicate_and_a_keyset_compile_and_validate() -> None:
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    group = dryv.group("catalogue")
    values = group.properties(
        {
            "Region": prop.string(),
            "Code": prop.string(),
            "State": prop.string(),
            "Count": prop.number.integer(),
        }
    )
    item = group.schemas(
        {
            "Item": schema(
                {
                    "region": field(values.Region),
                    "code": field(values.Code),
                    "state": field(values.State),
                }
            ).facets(storage=storage("items").primary_key("region", "code"))
        }
    ).Item
    query = (
        read_query(item)
        .params(
            {
                "limit": values.Count,
                "afterRegion": values.Region,
                "afterCode": values.Code,
            },
            optional=("afterRegion", "afterCode"),
        )
        .where(lambda row, _args: [row.column(item.field("state")).eq_value("published")])
        .select(lambda row: {"code": row.column(item.field("code"))})
        .keyset(limit="limit", after=["afterRegion", "afterCode"], max_limit=100)
    )
    group.queries({"Published": query})
    ir = compile_ir(dryv.app("paging").groups(group).snapshot())
    compiled = ir.queries["catalogue.Published"]
    assert isinstance(compiled, Query)
    assert compiled.keyset is not None and compiled.keyset.after == ["afterRegion", "afterCode"]
    [predicate] = compiled.where
    assert isinstance(predicate, QueryComparison)
    assert predicate.constant == "published" and predicate.parameter is None
    assert not [d for d in validate_runtime_ir(ir).diagnostics if d.code == "ir.query.invalid"]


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


@pytest.mark.parametrize("index", [-1, 1])
def test_schema_input_field_rejects_out_of_range_ports(index: int) -> None:
    group = dryv.group("bad-port")
    values = group.properties({"Text": prop.string()})
    request = group.schemas({"Request": schema({"title": field(values.Text)})}).Request
    find = operation().inputs(request)
    find.facets(
        http=http("GET", "/items").input(
            replace(find.input(0), index=index, field="title"), query_param("title")
        )
    )
    group.feature("Items").operation("Find", find)
    with pytest.raises(AuthoringValidationError, match="out of range"):
        compile_ir(dryv.app("bad-port").groups(group).snapshot())


def test_catalog_consumer_uses_only_public_authoring_imports_and_retains_reference() -> None:
    import ast

    consumer = FIXTURES / "catalog_app.py"
    reference = FIXTURES / "catalog_reference.py"
    assert reference.is_file()
    assert "Frozen pre-rewrite" in reference.read_text()
    imports = [
        node.module
        for node in ast.walk(ast.parse(consumer.read_text()))
        if isinstance(node, ast.ImportFrom) and node.module is not None
    ]
    assert any(name.startswith("dryv.author") for name in imports)
    assert all(".modules" not in name and ".contracts" not in name for name in imports)
