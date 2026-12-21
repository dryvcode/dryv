from __future__ import annotations

from dryv.author.modules.behavior.behavior import body as body
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import policy as policy
from dryv.author.modules.behavior.behavior import scope_binding as scope_binding
from dryv.author.modules.behavior.expressions import expression as expression
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.persistence.transactions import TransactionInput
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema
from dryv.author.modules.schema.schemas import storage as storage
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from dryv.compiler.modules.lowering import compile_document, compile_ir
from support.compilation import _compile_typescript


def test_find_star_expands_to_every_supported_operator_for_usage() -> None:
    core = dryv.group("core")
    values = core.properties({"Count": prop.number.integer()})
    core.schemas({"Item": schema({"count": field(values.Count).optional().find(filter="*")})})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    query = ir.schemas["core.Item"].fields["count"].find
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


def test_expressions_are_owned_declarations() -> None:
    core = dryv.group("core")
    core.expressions({"Always": expression.value(True).description("Always true")})

    ir = compile_ir(dryv.app("test").groups(core).snapshot())

    assert ir.expressions["core.Always"].group.ref == "#/groups/core"
    assert ir.expressions["core.Always"].description == "Always true"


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
    events = group.events({"Done": event().payload(shapes.Payload).delivery("at-least-once")})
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
            .add_store_access("control", write=True)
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
