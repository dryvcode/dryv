"""Durable planning must reject unsupported graphs before emitting executable plans."""

from pathlib import Path

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.execution.planning import execution_plan, plan_digest
from dryv.engine.modules.semantic.execution import validate_calls, validate_structure
from dryv.engine.modules.semantic.loading import load
from dryv.engine.modules.semantic.validation import validate_runtime_ir


@pytest.fixture
def execution_ir() -> DryvIR:
    root = Path(__file__).resolve().parents[7]
    ir = load(root / "source/engine/python/engine/tests/fixtures/ir/execution.ir.yaml")
    assert isinstance(ir, DryvIR)
    return ir


def test_execution_plan_is_deterministic_and_explicit(execution_ir: DryvIR) -> None:
    assert validate_runtime_ir(execution_ir).valid
    first = execution_plan(execution_ir, "Proof")
    assert plan_digest(first) == plan_digest(execution_plan(execution_ir, "Proof"))
    assert first.coordinator == "control"
    assert {item.namespace for item in first.stores} == {"execution_main", "execution_control"}
    assert first.events["#/events/Created"].payload.definitions


def test_wait_never_matches_its_own_payload(execution_ir: DryvIR) -> None:
    workflow = execution_ir.workflows["Wait"]
    wait = workflow.steps["wait"]
    assert wait.kind == "wait"
    source = workflow.output_bindings[0].source.model_copy(update={"path": ["value"]})
    wait.correlation[0] = wait.correlation[0].model_copy(update={"source": source})
    assert not validate_runtime_ir(execution_ir).valid
    with pytest.raises(ValueError, match="available before"):
        execution_plan(execution_ir, "Proof")


def test_wait_needs_a_producer_on_every_incoming_path(execution_ir: DryvIR) -> None:
    flow = execution_ir.workflows["ExternalComp"]
    first, wait = flow.steps["first"], flow.steps["wait"]
    assert first.kind == "operation" and first.compensation is not None and wait.kind == "wait"
    source = first.compensation.inputs[0].source.model_copy(update={"path": ["value"]})
    wait.correlation[0] = wait.correlation[0].model_copy(update={"source": source})
    assert validate_runtime_ir(execution_ir).valid
    execution_plan(execution_ir, "Proof")
    # Another branch reaches the wait directly, skipping the step that supplies its key.
    flow.steps["begin"] = first.model_copy(update={"compensation": None})
    start = flow.start.model_copy(update={"step": "begin"})
    edge = flow.transitions[0]
    flow.transitions.extend(
        [
            edge.model_copy(update={"from_ref": start, "to": flow.start}),
            edge.model_copy(update={"from_ref": start}),
        ]
    )
    execution_ir.workflows["ExternalComp"] = flow.model_copy(update={"start": start})
    assert not validate_runtime_ir(execution_ir).valid
    with pytest.raises(ValueError, match="available before"):
        execution_plan(execution_ir, "Proof")


def test_wait_rejects_duplicate_keys_and_durable_wait_requires_one(execution_ir: DryvIR) -> None:
    wait = execution_ir.workflows["Wait"].steps["wait"]
    assert wait.kind == "wait"
    wait.correlation.append(wait.correlation[0])
    assert not validate_runtime_ir(execution_ir).valid
    with pytest.raises(ValueError, match="duplicate"):
        execution_plan(execution_ir, "Proof")
    wait.correlation.clear()
    assert not validate_runtime_ir(execution_ir).valid
    with pytest.raises(ValueError, match="explicit correlation"):
        execution_plan(execution_ir, "Proof")


def test_payload_event_needs_explicit_mapping(execution_ir: DryvIR) -> None:
    execution_ir.operations["Create"] = execution_ir.operations["Create"].model_copy(
        update={"emissions": []}
    )
    with pytest.raises(ValueError, match="explicit binding"):
        execution_plan(execution_ir, "Proof")


def test_nested_workflow_recursion_is_rejected(execution_ir: DryvIR) -> None:
    nested = execution_ir.workflows["Nested"]
    call = next(step for step in nested.steps.values() if step.kind == "workflow")
    assert call.kind == "workflow"
    nested.steps[next(name for name, step in nested.steps.items() if step is call)] = (
        call.model_copy(
            update={"workflow": call.workflow.model_copy(update={"ref": "#/workflows/Nested"})}
        )
    )
    with pytest.raises(ValueError, match="cannot recurse"):
        validate_calls(execution_ir)


def test_branch_that_never_joins_is_rejected(execution_ir: DryvIR) -> None:
    workflow = execution_ir.workflows["All"]
    fork_name, fork = next(
        (name, step) for name, step in workflow.steps.items() if step.kind == "fork"
    )
    assert fork.kind == "fork"
    branch = next(edge.to.step for edge in workflow.transitions if edge.from_ref.step == fork_name)
    edge = next(edge for edge in workflow.transitions if edge.from_ref.step == branch)
    workflow.transitions[workflow.transitions.index(edge)] = edge.model_copy(
        update={"to": edge.to.model_copy(update={"step": branch})}
    )
    with pytest.raises(ValueError, match="reach its paired join"):
        validate_structure("#/workflows/All", workflow)


def test_cross_branch_join_payload_is_rejected(execution_ir: DryvIR) -> None:
    workflow = execution_ir.workflows["Race"]
    join = next(step for step in workflow.steps.values() if step.kind == "join")
    assert join.kind == "join"
    source = join.bindings[0].source
    assert source.kind == "step-output"
    join.bindings[0] = join.bindings[0].model_copy(
        update={
            "source": source.model_copy(
                update={
                    "step": source.step.model_copy(update={"step": join.bindings[1].branch.step})
                }
            )
        }
    )
    with pytest.raises(ValueError, match="declared branch"):
        validate_structure("#/workflows/Race", workflow)


def test_execution_pack_projects_the_immutable_plan(execution_ir: DryvIR) -> None:
    import json

    from dryv.engine.contracts.engine import TextFile
    from dryv.engine.contracts.generation.templates import (
        ContextRequirementSet,
        ExactContextRequirement,
    )
    from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
    from dryv.engine.modules.generation.planning import plan_project
    from dryv.engine.modules.generation.templates.paths import (
        InvocationEnvelope,
        validate_requirements,
    )
    from tests.modules.generation.planning.support import project_from_documents

    project = project_from_documents(
        ir=execution_ir.model_dump_json(by_alias=True),
        manifests={
            "execution": "version: dryv.pack/v1alpha1\nkey: execution\nsource: templates\ninfo: {title: Execution proof, version: '1'}\ncapabilities: {transaction_queries: true}\ntemplates: {plan: {}}\n"
        },
        resources=(
            TextFile(path="packs/execution/templates/{plan}/execution-plan.ts", content="plan"),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=tuple(
                ExactContextRequirement(path=f"pack.execution.{field}")
                for field in sorted(
                    ["document", "schema_document", "record_schema_document", "digest"]
                )
            )
        ),
        InvocationEnvelope(),
    )
    context = DemandDrivenContextProjector().project(project, plan, plan.artifacts[0], requirements)
    projected = context.root["pack"]
    assert isinstance(projected, dict)
    execution = projected["execution"]
    assert isinstance(execution, dict)
    expected = execution_plan(execution_ir, "Proof")
    assert execution["document"] == expected.model_dump_json(by_alias=True)
    assert execution["digest"] == plan_digest(expected)
    assert isinstance(execution["schema_document"], str)
    assert json.loads(execution["schema_document"])["title"] == "ExecutionPlan"


def test_transaction_query_plans_are_typed_and_same_store(execution_ir: DryvIR) -> None:
    from dryv.engine.modules.generation.persistence.planning import persistence_plan

    atomic = persistence_plan(execution_ir, "Atomic", execution_ir.operations["Atomic"])
    assert atomic.atomic is not None
    assert atomic.store == "main"
    assert atomic.atomic.isolation == "serializable"
    assert [step.definition.name for step in atomic.atomic.steps] == ["created", "read"]
    assert atomic.atomic.steps[0].operation is not None
    assert atomic.atomic.steps[0].operation.write is not None


def test_transaction_bindings_cannot_escape_a_savepoint(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.transactions import (
        TransactionQuery,
        TransactionValue,
    )
    from dryv.engine.modules.semantic.transactions import validate_transaction

    query = execution_ir.queries["AtomicSavepoint"]
    assert isinstance(query, TransactionQuery)
    query = query.model_copy(update={"result": TransactionValue(kind="step", step="temporary")})
    with pytest.raises(ValueError, match="earlier available"):
        validate_transaction(execution_ir, query)


def test_transaction_read_only_and_cross_store_calls_fail(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.semantic.transactions import validate_transaction

    query = execution_ir.queries["Atomic"]
    assert isinstance(query, TransactionQuery)
    with pytest.raises(ValueError, match="read-only"):
        validate_transaction(execution_ir, query.model_copy(update={"read_only": True}))
    with pytest.raises(ValueError, match="cross stores"):
        validate_transaction(
            execution_ir,
            query.model_copy(
                update={"store": query.store.model_copy(update={"ref": "#/stores/control"})}
            ),
        )


def test_transaction_executor_pack_must_declare_capability(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.engine import TextFile
    from dryv.engine.modules.generation.planning import plan_project
    from tests.modules.generation.planning.support import project_from_documents

    project = project_from_documents(
        ir=execution_ir.model_dump_json(by_alias=True),
        manifests={
            "unsafe": "version: dryv.pack/v1alpha1\nkey: unsafe\nsource: templates\ninfo: {title: Unsafe executor, version: '1'}\nselections: {ops: {subject: operation, scope: each}}\ntemplates: {repository: {$ref: '#/selections/ops', output: {symbol: '$(subject.name.pascal)UseCase'}}}\nprovides: {operation.usecase: {$ref: '#/templates/repository'}}\n"
        },
        resources=(
            TextFile(
                path="packs/unsafe/templates/{repository}/$(subject.name.kebab).ts",
                content="unsafe",
            ),
        ),
    )
    plan = plan_project(project)
    assert not plan.success
    assert any(item.code == "pack.transaction_queries.unsupported" for item in plan.diagnostics), (
        plan.diagnostics
    )


def test_nested_expression_context_rejects_unavailable_step(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.transactions import (
        TransactionQuery,
        TransactionValue,
    )
    from dryv.engine.modules.semantic.transactions import validate_transaction

    query = execution_ir.queries["AtomicBranches"]
    assert isinstance(query, TransactionQuery)
    nested = TransactionValue(
        kind="object",
        fields={
            "nested": TransactionValue(
                kind="object",
                fields={"future": TransactionValue(kind="step", step="notYetAvailable")},
            )
        },
    )
    query = query.model_copy(
        update={
            "steps": [
                query.steps[0],
                query.steps[1].model_copy(update={"input": nested}),
                *query.steps[2:],
            ]
        }
    )
    with pytest.raises(ValueError, match="earlier available"):
        validate_transaction(execution_ir, query)


def test_portable_transaction_isolation_is_unspecified_and_inherited(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.semantic.transactions import transaction_isolation

    query = execution_ir.queries["AtomicNested"]
    assert isinstance(query, TransactionQuery)
    inherited = query.model_copy(update={"isolation": None})
    assert transaction_isolation(execution_ir, inherited) == "serializable"
    ordinary = execution_ir.queries["AtomicQuiet"]
    assert isinstance(ordinary, TransactionQuery)
    assert (
        transaction_isolation(execution_ir, ordinary.model_copy(update={"isolation": None})) is None
    )


def test_backend_capabilities_reject_savepoints_and_sql_isolation(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.generation.packs.backends import BackendCapabilities
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.generation.persistence.capabilities import validate_backend_operation

    mongo = BackendCapabilities(
        backend="mongodb",
        queries=["fields", "filters", "relations", "nested", "counts"],
        transactions=True,
        transaction_baseline="snapshot",
        isolation=["snapshot"],
    )
    with pytest.raises(ValueError, match="isolation serializable"):
        validate_backend_operation(execution_ir, "#/operations/Atomic", mongo)
    query = execution_ir.queries["AtomicSavepoint"]
    assert isinstance(query, TransactionQuery)
    execution_ir.queries["AtomicSavepoint"] = query.model_copy(update={"isolation": "snapshot"})
    with pytest.raises(ValueError, match="savepoint optional"):
        validate_backend_operation(execution_ir, "#/operations/AtomicSavepoint", mongo)


def test_backend_baseline_and_custom_binding_are_explicit() -> None:
    from pydantic import ValidationError

    from dryv.engine.contracts.generation.packs.backends import BackendCapabilities
    from dryv.engine.contracts.generation.usage.packs import OperationImplementationBinding

    with pytest.raises(ValidationError, match="baseline"):
        BackendCapabilities(backend="custom", transactions=True)
    with pytest.raises(ValidationError, match="root aliases"):
        OperationImplementationBinding.model_validate(
            {"operation": {"$ref": "#/operations/Custom"}, "module": "../custom", "symbol": "run"}
        )
    binding = OperationImplementationBinding.model_validate(
        {"operation": {"$ref": "#/operations/Custom"}, "module": "@app/custom", "symbol": "run"}
    )
    assert binding.target == "application"


def test_typed_custom_participants_lower_without_inventing_a_query(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.behavior.operations import OperationEffects
    from dryv.engine.contracts.semantic.foundation.refs import StoreRef
    from dryv.engine.modules.generation.persistence.planning import persistence_plan

    source = execution_ir.operations["CreateQuiet"]
    custom = source.model_copy(
        update={
            "mutation": None,
            "effects": OperationEffects(
                writes=[StoreRef(ref="#/stores/main")], transaction="participant"
            ),
        }
    )
    plan = persistence_plan(execution_ir, "Custom", custom)
    assert plan.custom is not None and plan.custom.writes == ["#/stores/main"]
    assert plan.store == "main" and plan.transaction
    assert plan.read is None and plan.write is None


def test_database_objects_reuse_canonical_read_plans(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.queries import Query
    from dryv.engine.contracts.semantic.definitions.schemas import StorageView
    from dryv.engine.contracts.semantic.foundation.refs import QueryRef
    from dryv.engine.modules.generation.migrations.objects import database_objects_plan

    query = execution_ir.queries["ReadItem"]
    assert isinstance(query, Query)
    execution_ir.queries["ItemRows"] = query.model_copy(update={"parameters": {}, "where": []})
    source = execution_ir.schemas["Item"]
    execution_ir.schemas["Item"] = source.model_copy(
        update={
            "views": {
                "current_items": StorageView(
                    query=QueryRef(ref="#/queries/ItemRows"), lifecycle="objects"
                )
            }
        }
    )
    plan = database_objects_plan(execution_ir, "main", "postgresql", [])
    assert len(plan.views) == 1
    assert plan.views[0].read.read is not None
    assert plan.views[0].read.read.root == "#/schemas/Item"
    assert plan.views[0].namespace == "business"


def test_storage_hook_bindings_and_recursive_effects_are_validated(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.hooks import ChangeBinding, StorageHook
    from dryv.engine.contracts.semantic.foundation.refs import OperationRef
    from dryv.engine.modules.semantic.storage_hooks import validate_storage_hooks

    schema = execution_ir.schemas["Item"]
    assert schema.facets is not None and schema.facets.storage is not None
    hook = StorageHook(
        name="Audit",
        event="insert",
        timing="after",
        coverage="managed-writes",
        operation=OperationRef(ref="#/operations/CreateQuiet"),
        inputs={
            "id": ChangeBinding(source="current", path=["id"]),
            "value": ChangeBinding(source="current", path=["value"]),
        },
    )
    execution_ir.schemas["Item"] = schema.model_copy(
        update={
            "facets": schema.facets.model_copy(
                update={"storage": schema.facets.storage.model_copy(update={"hooks": [hook]})}
            )
        }
    )
    with pytest.raises(ValueError, match="recursive storage hook"):
        validate_storage_hooks(execution_ir, "Item")
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="unavailable"):
        hook.model_validate(
            {
                **hook.model_dump(by_alias=True),
                "inputs": {"id": {"source": "previous", "path": ["id"]}},
            }
        )


def test_query_expression_types_lower_to_the_shared_read_plan(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.semantic.definitions.queries import Query, QueryExpressionSelection
    from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef, PrimitivePropertyRef
    from dryv.engine.modules.generation.persistence.planning import persistence_plan
    from dryv.engine.modules.semantic.validation.definitions.query_selection import (
        validate_query_expression,
    )

    query = execution_ir.queries["ReadItem"]
    assert isinstance(query, Query)
    rule = ExpressionRef(ref="#/expressions/demo.No")
    selection = QueryExpressionSelection(
        kind="expression", rule=rule, value=PrimitivePropertyRef(ref="#/properties/primitives/Flag")
    )
    validate_query_expression(execution_ir, "Item", rule, selection.value.ref)
    validate_query_expression(execution_ir, "Item", rule, None)
    execution_ir.queries["ReadItem"] = query.model_copy(
        update={"rules": [rule], "select": {**query.select, "flag": selection}}
    )
    plan = persistence_plan(execution_ir, "ReadItem", execution_ir.operations["ReadItem"])
    assert plan.read is not None and plan.read.rules
    assert any(item.kind == "expression" and item.rule is not None for item in plan.read.select)
    with pytest.raises(ValueError, match="declared type"):
        validate_query_expression(execution_ir, "Item", rule, "#/properties/primitives/Text")


def test_database_object_context_projects_explicit_custom_bindings(execution_ir: DryvIR) -> None:
    import json

    from dryv.engine.contracts.engine import TextFile
    from dryv.engine.contracts.generation.templates import (
        ContextRequirementSet,
        ExactContextRequirement,
    )
    from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
    from dryv.engine.modules.generation.planning import plan_project
    from dryv.engine.modules.generation.templates.paths import (
        InvocationEnvelope,
        validate_requirements,
    )
    from tests.modules.generation.planning.support import project_from_documents

    project = project_from_documents(
        ir=execution_ir.model_dump_json(by_alias=True),
        manifests={
            "objects": "version: dryv.pack/v1alpha1\nkey: objects\nsource: templates\ninfo: {title: Objects, version: '1'}\ntemplates: {objects: {}}\n"
        },
        resources=(
            TextFile(path="packs/objects/templates/{objects}/objects.ts", content="objects"),
        ),
    )
    usage = project.workspace.files[0]
    assert isinstance(usage, TextFile)
    amended = (
        usage.content.replace(
            "  objects:\n",
            "  objects:\n    store: {$ref: '#/stores/main'}\n    implementations: [{operation: {$ref: '#/operations/ReadItem'}, module: '@custom/read', symbol: readItem}]\n",
            1,
        )
        + "\nstores:\n  main: {driver: postgresql,database: proof,runtime_env: DB,admin_env: ADMIN}\n"
    )
    project = project.model_copy(
        update={
            "workspace": project.workspace.model_copy(
                update={
                    "files": [
                        TextFile(path="dryv.yaml", content=amended),
                        *project.workspace.files[1:],
                    ]
                }
            )
        }
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(path="pack.database.document"),
                ExactContextRequirement(path="pack.database.implementations[].module"),
            )
        ),
        InvocationEnvelope(),
    )
    context = DemandDrivenContextProjector().project(project, plan, plan.artifacts[0], requirements)
    database = context.root["pack"]
    assert isinstance(database, dict)
    objects = database["database"]
    assert isinstance(objects, dict)
    document = objects["document"]
    assert isinstance(document, str)
    assert json.loads(document)["implementations"][0]["module"] == "@custom/read"


def test_only_explicit_execution_roots_are_selectable(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.generation.packs.selection import Selection
    from dryv.engine.modules.generation.planning.selection import (
        build_semantic_indexes,
        matches_selection,
    )
    from dryv.engine.modules.generation.planning.selection.applications import scope_indexes

    selector = Selection.model_validate(
        {"subject": "workflow", "filter": {"all": {"durable": True}}, "scope": "each"}
    )
    app = execution_ir.applications["Proof"]
    assert app.execution is not None
    app.execution.workflows[:] = [
        w for w in app.execution.workflows if w.ref == "#/workflows/Nested"
    ]
    indexes = build_semantic_indexes(execution_ir)

    def selected(name: str | None, operations: str) -> set[str]:
        scoped = scope_indexes(indexes, name, operations, set())
        return {
            subject.identity.ref
            for subject in scoped.selection.subjects
            if subject.identity.subject == "workflow" and matches_selection(subject, selector)
        }

    assert selected("Proof", "provided") == {"#/workflows/Nested"}
    assert selected("Proof", "consumed") == selected(None, "all") == set()
    assert "#/workflows/Sequential" in execution_plan(execution_ir, "Proof").workflows


def test_workflow_projector_carries_access_undo_and_wait_bindings(execution_ir: DryvIR) -> None:
    from dryv.engine.contracts.engine import TextFile
    from dryv.engine.contracts.generation.templates import (
        ContextRequirementSet,
        ExactContextRequirement,
    )
    from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
    from dryv.engine.modules.generation.planning import plan_project
    from dryv.engine.modules.generation.templates.paths import (
        InvocationEnvelope,
        validate_requirements,
    )
    from tests.modules.generation.planning.support import project_from_documents

    project = project_from_documents(
        ir=execution_ir.model_dump_json(by_alias=True),
        manifests={
            "flows": """version: dryv.pack/v1alpha1
key: flows
source: templates
info: {title: Flows, version: '1'}
capabilities: {transaction_queries: true}
selections: {flows: {subject: workflow, scope: each}}
templates: {flow: {$ref: '#/selections/flows'}}
"""
        },
        resources=(
            TextFile(path="packs/flows/templates/{flow}/$(subject.name.kebab).txt", content="flow"),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = next(
        item for item in plan.artifacts if item.workspace_path.endswith("external-comp.txt")
    )
    paths = (
        "on_cancel",
        "on_failure",
        "steps[].name.raw",
        "steps[].access.authenticated",
        "steps[].compensation.operation.name.raw",
        "steps[].compensation.access.authenticated",
        "steps[].compensation.execution.mode",
        "steps[].compensation.inputs[].source.step.name.raw",
        "steps[].payload.schema.name.raw",
        "steps[].correlation[].source.path[].raw",
        "steps[].correlation[].event_path[].raw",
        "steps[].correlation[].source.port.index",
    )
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=tuple(ExactContextRequirement(path=f"workflow.{path}") for path in sorted(paths))
        ),
        InvocationEnvelope(subject="workflow", scope="each"),
    )
    root = (
        DemandDrivenContextProjector()
        .project(project, plan, artifact, requirements)
        .root["workflow"]
    )
    assert isinstance(root, dict)
    assert root["on_cancel"] == "compensate" and root["on_failure"] == "park"
    steps = root["steps"]
    assert isinstance(steps, list)
    first, wait = steps
    assert isinstance(first, dict) and isinstance(wait, dict)
    assert first["access"] == {"authenticated": False}
    assert first["compensation"] == {
        "operation": {"name": {"raw": "UndoSideEffect"}},
        "access": {"authenticated": False},
        "execution": {"mode": "sync"},
        "inputs": [{"source": {"step": {"name": {"raw": "first"}}}}],
    }
    assert wait["compensation"] is None
    assert wait["payload"] == {"schema": {"name": {"raw": "Payload"}}}
    assert wait["correlation"] == [
        {
            "event_path": [{"raw": "value"}],
            "source": {"port": {"index": 0}, "path": [{"raw": "value"}]},
        }
    ]
