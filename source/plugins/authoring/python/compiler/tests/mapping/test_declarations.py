from __future__ import annotations

from dryv.author.modules.behavior.behavior import http as http
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import port as port
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.interaction.interaction import output_from as output_from
from dryv.author.modules.interaction.interaction import part as part
from dryv.author.modules.interaction.interaction import surface as surface
from dryv.author.modules.interaction.interaction import view as view
from dryv.author.modules.persistence.queries import read_query as read_query
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema
from dryv.author.modules.schema.schemas import storage as storage
from dryv.engine.contracts.semantic.definitions.queries import Query, QueryComparison

from dryv.compiler.modules.lowering import compile_document, compile_ir
from support.compilation import FIXTURES, _catalog_python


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
