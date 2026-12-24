from __future__ import annotations

from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import policy as policy
from dryv.author.modules.behavior.behavior import rpc as rpc
from dryv.author.modules.behavior.behavior import scope_binding as scope_binding
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema
from dryv.author.modules.schema.schemas import storage as storage
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from dryv.compiler.modules.lowering import compile_ir
from support.compilation import _compile_typescript


def test_an_rpc_facet_compiles_validates_and_matches_the_typescript_author() -> None:
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    files = dryv.group("files")
    sync = files.feature("Sync", scope="Transport")
    values = files.properties({"Id": prop.string.uuid()})
    models = files.schemas({"File": schema({"id": field(values.Id)}).role("entity")})
    files.properties(
        {
            "Notice": prop.union(
                discriminant="kind",
                representation="internal",
                members={"added": models.File, "removed": models.File},
            )
        }
    )
    push = operation().inputs(id=values.Id).outputs(models.File).facets(rpc=rpc())
    pull = operation().inputs(id=values.Id).outputs(models.File).facets(rpc=rpc("files.fetch"))
    sync.operations({"Push": push, "Pull": pull})

    ir = compile_ir(dryv.app("rpc-parity").groups(files).snapshot())
    assert ir.properties.unions["files.Notice"].representation == "internal"
    assert ir.features["files.Sync"].module_scope == "Transport"
    assert ir.operations["files.Push"].facets.rpc is not None
    assert ir.operations["files.Push"].facets.rpc.method is None
    assert ir.operations["files.Pull"].facets.rpc is not None
    assert ir.operations["files.Pull"].facets.rpc.method == "files.fetch"
    assert validate_runtime_ir(ir).valid
    assert semantic_ir_digest(ir) == semantic_ir_digest(_compile_typescript("rpc-parity"))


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
        mutation.create(models.Item)
        .set(
            assign(models.Item.field("id"), generated_uuid()),
            assign(models.Item.field("name"), from_input(create.input(0))),
        )
        .on_conflict("ignore")
    )
    remove = operation().role("delete").inputs(id=values.Id)
    remove.mutation(
        mutation.delete(models.Item)
        .select(assign(models.Item.field("id"), from_input(remove.input(0))))
        .succeed_if_missing()
    )
    domain.operations({"CreateItem": create, "RemoveItem": remove})
    ir = compile_ir(dryv.app("mutation-parity").groups(domain).snapshot())
    assert semantic_ir_digest(ir) == semantic_ir_digest(_compile_typescript("mutation-parity"))
    assert validate_runtime_ir(ir).valid
    activity = ir.operations["domain.CreateItem"].mutation
    assert activity is not None and activity.on_conflict == "ignore"
    deletion = ir.operations["domain.RemoveItem"].mutation
    assert deletion is not None and deletion.on_missing == "succeed"
    activity.set[1] = activity.set[1].model_copy(
        update={"field": activity.set[1].field.model_copy(update={"field": "removed"})}
    )
    assert any(
        item.code == "ir.persistence.invalid" for item in validate_runtime_ir(ir).diagnostics
    )


def test_typescript_read_backed_guard_passes_engine_and_native_planning() -> None:
    from dryv.engine.modules.generation.persistence.capabilities import validate_native_plan
    from dryv.engine.modules.generation.persistence.planning import persistence_plan

    ir = _compile_typescript("guard")
    plan = persistence_plan(ir, "geo.GuardArea", ir.operations["geo.GuardArea"])
    validate_native_plan(plan)
    assert plan.atomic is not None
    assert [step.definition.kind for step in plan.atomic.steps] == ["call", "require"]
