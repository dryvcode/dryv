"""Every EXPECT_ERROR line must be rejected by both checkers. Never executed."""

from authoring_preview import dryv
from authoring_preview.app import App
from authoring_preview.event import Emission, Event
from authoring_preview.http import Http, body
from authoring_preview.interaction import Collect, Present
from authoring_preview.mutation import assign, increment
from authoring_preview.operation import Operation
from authoring_preview.operation import helpers as oh
from authoring_preview.operation.participation import PARTICIPANT
from authoring_preview.query import Arguments, QueryValue
from authoring_preview.query.filter import CONTAINS
from authoring_preview.read import Read
from authoring_preview.schema import Field, role
from authoring_preview.schema import helpers as sh
from authoring_preview.schema.role import ENTITY
from authoring_preview.storage import Storage
from authoring_preview.theme import Dimension, Token
from authoring_preview.transaction.isolation import SERIALIZABLE
from authoring_preview.transactions import Value
from authoring_preview.type import Type
from authoring_preview.workflow import Call, FlowValue
from capability_examples.approval import RequestPort, Reserve
from capability_examples.interaction import Brand
from capability_examples.reporting import Search
from collaboration.behavior import (
    Forbidden,
    MemberContext,
    MoveTask,
    MoveTaskPlan,
    TaskList,
    TaskView,
    WorkspaceCheck,
    WorkspaceMember,
)
from collaboration.models import MoveTaskInput, Task, TaskKey
from collaboration.ports import ReceiveTask, Signal
from collaboration.stores import CollaborationStores
from collaboration.values import Title, collaboration

missing = Task.nonexistent  # EXPECT_ERROR: unknown-field
dryv.field(Title).default(42)  # EXPECT_ERROR: wrong-default
dryv.field(Title).nullable().default(42)  # EXPECT_ERROR: nullable-default
dryv.field(Title).array().default(["task", 42])  # EXPECT_ERROR: array-item
dryv.http.post("/tasks").input(MoveTask.output, dryv.body())  # EXPECT_ERROR: reversed-port
Count = collaboration.property("Count", dryv.property.integer())
dryv.field(Count).query(filter=(dryv.StringFilter.CONTAINS,))  # EXPECT_ERROR: query-domain


def incompatible_binding(count: Value[int]) -> None:
    dryv.bind(MoveTaskInput.task_id, count)  # EXPECT_ERROR: binding-value


dryv.SchemaFacets(storage=Task.id)  # EXPECT_ERROR: wrong-facet


Signal.input.field(TaskKey.id)  # EXPECT_ERROR: absent-input
absent_schema = Signal.output.schema  # EXPECT_ERROR: absent-output
dryv.http.get("/signal").input(Signal.input, dryv.body())  # EXPECT_ERROR: absent-binding
dryv.http.post("/tasks").input(MoveTask.input)  # EXPECT_ERROR: missing-source
dryv.http.post("/tasks").output(MoveTask.output)  # EXPECT_ERROR: missing-response
MoveTask.query(WorkspaceMember)  # EXPECT_ERROR: query-kind
MoveTask.query(Forbidden)  # EXPECT_ERROR: failure-as-query
MoveTask.requires(TaskList)  # EXPECT_ERROR: policy-kind
dryv.operation(input=TaskKey, output=TaskKey).query(MoveTaskPlan)  # EXPECT_ERROR: transaction-shape
dryv.OperationFacets(http=Task.facets().storage)  # EXPECT_ERROR: operation-facet-kind


def invalid_calls(tx: dryv.Transaction[TaskKey]) -> None:
    binding = dryv.bind(TaskKey.id, tx.input.field(TaskKey.id))
    tx.call("signal", Signal, binding)  # EXPECT_ERROR: absent-call-input
    result = tx.call("consume", ReceiveTask, dryv.bind(TaskKey.id, tx.input.field(TaskKey.id)))
    result.field(TaskKey.id)  # EXPECT_ERROR: absent-call-output
    tx.require(TaskList, Forbidden)  # EXPECT_ERROR: guard-kind


collaboration.policy("WrongContext", provides={"actor": Forbidden})  # EXPECT_ERROR: property-kind


bad_app = dryv.app("bad")
bad_app.stores(CollaborationStores, default="main")  # EXPECT_ERROR: default-store-kind
dryv.app("bad").access_store("main")  # EXPECT_ERROR: access-store-kind
dryv.storage("tasks", store="main")  # EXPECT_ERROR: storage-reference-kind
MoveTask.effects(writes=("main",))  # EXPECT_ERROR: effect-reference-kind
MoveTask.effects(transaction="participant")  # EXPECT_ERROR: participation-enum
collaboration.schema("BadRole", role="entity")  # EXPECT_ERROR: schema-role-enum
dryv.field(Title).query(filter=("equal",))  # EXPECT_ERROR: filter-enum
dryv.read(Task).select({"id": Task.id})  # EXPECT_ERROR: dictionary-selection
missing_slot = MemberContext.missing  # EXPECT_ERROR: unknown-slot
missing_result = TaskView.missing  # EXPECT_ERROR: unknown-shape-field
dryv.http("POST", "/tasks")  # EXPECT_ERROR: method-factory


def context_bindings(tx: dryv.Transaction[MoveTaskInput], number: Value[int]) -> None:
    dryv.bind(MemberContext.workspace_id, number)  # EXPECT_ERROR: context-value-type
    context = dryv.bind(WorkspaceCheck.request, tx.input)
    dryv.result(TaskKey, context)  # EXPECT_ERROR: result-binding-kind


Field(Title).default(42)  # EXPECT_ERROR: constructor-default-type
Field(Title).nullable().default(42)  # EXPECT_ERROR: constructor-nullable-type
Field(Title).array().default([42])  # EXPECT_ERROR: constructor-array-type
typed_operation = Operation(input=TaskKey, output=TaskKey)
typed_operation.query(MoveTaskPlan)  # EXPECT_ERROR: constructor-query-shape
Operation().input.field(TaskKey.id)  # EXPECT_ERROR: constructor-absent-input
input_only = Operation(input=TaskKey)
missing_output = input_only.output.schema  # EXPECT_ERROR: constructor-absent-output
output_only = Operation(output=TaskKey)
Http.post("/tasks").input(output_only.output, body())  # EXPECT_ERROR: constructor-port-direction
sh.Facets(storage=Task.id)  # EXPECT_ERROR: schema-helper-facet-type
oh.Facets(http=Task.facets().storage)  # EXPECT_ERROR: operation-helper-facet-type
App("bad").stores(CollaborationStores, default="main")  # EXPECT_ERROR: constructor-default-store
App("bad").access_store("main")  # EXPECT_ERROR: constructor-access-store-type
sh.Field(Title)  # EXPECT_ERROR: schema-helper-boundary
oh.Operation()  # EXPECT_ERROR: operation-helper-boundary


Field.project(Title)  # EXPECT_ERROR: projection-requires-source-field
Field.project(Task.parent_id).default(42)  # EXPECT_ERROR: projection-preserves-nullable-type
collaboration.schema("WrongRole", role=CONTAINS)  # EXPECT_ERROR: enum-role-domain
Field(Title).query(filter=(ENTITY,))  # EXPECT_ERROR: enum-filter-domain
MoveTask.effects(transaction=SERIALIZABLE)  # EXPECT_ERROR: enum-participation-domain
missing_role = role.MISSING  # EXPECT_ERROR: enum-member-name


def isolation_domain(value: dryv.Isolation) -> None:
    pass


isolation_domain(PARTICIPANT)  # EXPECT_ERROR: enum-isolation-domain


Storage().references("Bad", fields=(Task.id,), target=(Task,))  # EXPECT_ERROR: target-kind
Storage().references("Bad", fields=(Title,), target=(Task.id,))  # EXPECT_ERROR: source-kind


Storage().identity(Title)  # EXPECT_ERROR: identity-field-kind
Storage().same("Bad", through=Title, match=(Task.workspace_id,))  # EXPECT_ERROR: same-through-kind
Storage().same("Bad", through=Task.parent_id, match=(Title,))  # EXPECT_ERROR: same-match-kind

s = Storage()
f = Task.id
s.references("Bad", through=Title, match=(f, f))  # EXPECT_ERROR: through-kind
s.references("Bad", through=f, match=(f, Title))  # EXPECT_ERROR: match-kind
s.references("Bad", through=f, fields=(f,), target=(f,))  # EXPECT_ERROR: mixed-reference-forms

# New APIs preserve value types and declaration kinds.

assign(Task.title, increment())  # EXPECT_ERROR: assignment-value
s = Storage()
s.references("Bad", through=Title, match=(f, f))  # EXPECT_ERROR: through-property
wrong_event = Event(payload=Task)
MoveTask.emission(wrong_event, Emission.literal(1))  # EXPECT_ERROR: event-payload
MoveTask.requires(Forbidden)  # EXPECT_ERROR: policy-kind
collaboration.projection("Bad", source=Task, purpose=ENTITY)  # EXPECT_ERROR: projection-purpose

# Completion APIs keep query types, workflow directions, and theme kinds separate.


def invalid_query_values(row: QueryValue[str], args: Arguments) -> None:
    row.equal(args.field(Search.limit))  # EXPECT_ERROR: query-parameter-value
    row.literal(42)  # EXPECT_ERROR: query-literal-value


Read(Task).page(limit=Search.title, offset=Search.offset, maximum=1)  # EXPECT_ERROR: page-type
Present(MoveTask.input)  # EXPECT_ERROR: present-output-direction
Collect(MoveTask.output)  # EXPECT_ERROR: collect-input-direction


def invalid_workflow_value(value: FlowValue[str]) -> None:
    Call(Reserve).input(Reserve.input, value)  # EXPECT_ERROR: workflow-input-value


missing_workflow_port = RequestPort.missing  # EXPECT_ERROR: workflow-port-name
wrong_theme_kind: Token[Dimension] = Token.alias(Brand.white)  # EXPECT_ERROR: theme-token-kind
bad = Type.ref(Title).array().nullable().missing  # EXPECT_ERROR: type-member

bad_array: Field[list[str] | None] = Field(Title).nullable().array()  # EXPECT_ERROR: order

hook_target = MoveTask.input.field(MoveTaskInput.task_id)
bad = dryv.bind(hook_target, dryv.Change.current(Field(Count)))  # EXPECT_ERROR: hook-value
bad = dryv.bind(MoveTask.output, dryv.Change.current(Task.id))  # EXPECT_ERROR: hook-direction
