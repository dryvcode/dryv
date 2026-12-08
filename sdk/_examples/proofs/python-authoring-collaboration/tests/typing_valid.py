"""Consumer typing assertions, checked by both mypy and Pyright."""

from typing import assert_type

from authoring_preview import dryv
from authoring_preview.app import App
from authoring_preview.http import Http, body, respond, status
from authoring_preview.http.status import OK
from authoring_preview.interfaces import Response
from authoring_preview.operation import Operation, participation
from authoring_preview.operation import helpers as oh
from authoring_preview.operation.participation import PARTICIPANT
from authoring_preview.operations import InputField, InputPort, OutputPort
from authoring_preview.query import Argument, Arguments, QueryValue, filter
from authoring_preview.query.filter import CONTAINS, EQUAL
from authoring_preview.schema import Field, role
from authoring_preview.schema import helpers as sh
from authoring_preview.schema.role import ENTITY
from authoring_preview.storage import Storage
from authoring_preview.theme import Color, Token
from authoring_preview.transaction import isolation
from authoring_preview.transaction.isolation import SERIALIZABLE
from authoring_preview.transactions import ObjectValue
from authoring_preview.type import Type
from authoring_preview.workflow import Call, FlowValue
from capability_examples.approval import Approval, Request, RequestPort, Reserve
from capability_examples.interaction import Brand
from capability_examples.reporting import Search
from collaboration.behavior import (
    AssigneeView,
    MemberContext,
    MoveTask,
    TaskView,
    WorkspaceCheck,
    WorkspaceMember,
)
from collaboration.models import MoveTaskInput, Task, TaskKey
from collaboration.ports import ProvideTaskKey, ReceiveTask, Signal
from collaboration.stores import CollaborationStores
from collaboration.task_base import TaskBase
from collaboration.values import Title
from collaboration.workspace_task import WorkspaceTask

assert_type(Task.title, dryv.Field[str])
assert_type(Task.parent_id, dryv.Field[str | None])
assert_type(dryv.field(Title).optional().array().nullable(), dryv.Field[list[str] | None])
assert_type(MoveTask.input.field(MoveTaskInput.task_id), InputField[str])
assert_type(dryv.field(Title).default("A task"), dryv.Field[str])

assert_type(Task.facets(), dryv.SchemaFacets)
assert_type(Task.relations(), tuple[dryv.Relation, ...])


assert_type(Task.id, dryv.Field[str])
assert_type(TaskBase.id, dryv.Field[str])
assert_type(Signal.input, None)
assert_type(Signal.output, None)
assert_type(ReceiveTask.input, InputPort[TaskKey])
assert_type(ReceiveTask.output, None)
assert_type(ProvideTaskKey.input, None)
assert_type(ProvideTaskKey.output, OutputPort[TaskKey])
assert_type(MoveTask.input.field(MoveTaskInput.task_id), InputField[str])


def absent_calls(tx: dryv.Transaction[TaskKey]) -> None:
    tx.call("signal", Signal)
    assert_type(
        tx.call("consume", ReceiveTask, dryv.bind(TaskKey.id, tx.input.field(TaskKey.id))), None
    )
    assert_type(tx.call("produce", ProvideTaskKey), ObjectValue[TaskKey])


assert_type(MoveTaskInput.new_parent_id, dryv.Field[str | None])


assert_type(CollaborationStores.main, dryv.Store)
assert_type(MemberContext.workspace_id, dryv.ScalarSlot[str])
assert_type(WorkspaceCheck.request, dryv.ObjectSlot[MoveTaskInput])
assert_type(
    dryv.Environment(WorkspaceCheck).field(WorkspaceCheck.request), dryv.ObjectExpr[MoveTaskInput]
)
assert_type(TaskView.id, dryv.Column[str])
assert_type(TaskView.assignee, dryv.Related[AssigneeView])


def typed_context(tx: dryv.Transaction[MoveTaskInput]) -> None:
    assert_type(tx.policy(WorkspaceMember, MemberContext.workspace_id), dryv.Value[str])
    assert_type(dryv.bind(WorkspaceCheck.request, tx.input), dryv.ContextBinding)
    assert_type(
        dryv.bind(MoveTaskInput.task_id, tx.input.field(MoveTaskInput.task_id)), dryv.FieldBinding
    )


# Both import styles resolve the same classes and preserve generic constructor inference.
assert_type(Field(Title), dryv.Field[str])
assert_type(Field(Title).array().nullable(), dryv.Field[list[str] | None])
assert_type(Field(Title).optional().default("task"), dryv.Field[str])
assert_type(Operation(), dryv.Operation[None, None])
assert_type(Operation(input=TaskKey), dryv.Operation[InputPort[TaskKey], None])
assert_type(Operation(output=TaskKey), dryv.Operation[None, OutputPort[TaskKey]])
assert_type(
    Operation(input=MoveTaskInput, output=TaskKey),
    dryv.Operation[InputPort[MoveTaskInput], OutputPort[TaskKey]],
)
assert_type(sh.Facets(), dryv.SchemaFacets)
assert_type(oh.Facets(), dryv.OperationFacets)
assert_type(Http.post("/tasks").input(MoveTask.input, body()), Http)
assert_type(respond(Http.Status.OK), Response)
assert_type(App("typed"), App)

assert_type(sh.project_field(Task.id), dryv.Field[str])


assert_type(Field.project(Task.id), dryv.Field[str])
assert_type(Field.project(Task.parent_id), dryv.Field[str | None])
assert_type(Field(Title).query(filter=(EQUAL, CONTAINS)), dryv.Field[str])
assert_type(Field(Title).query(filter=(filter.PREFIX,)), dryv.Field[str])
assert_type(respond(OK), Response)
assert_type(respond(status.OK), Response)


def accepts_role(value: dryv.SchemaRole) -> None:
    pass


def accepts_participation(value: dryv.Participation) -> None:
    pass


def accepts_isolation(value: dryv.Isolation) -> None:
    pass


accepts_role(ENTITY)
accepts_role(role.ENTITY)
accepts_participation(PARTICIPANT)
accepts_participation(participation.FORBIDDEN)
accepts_isolation(SERIALIZABLE)
accepts_isolation(isolation.READ_COMMITTED)


assert_type(Task.id, dryv.Field[str])
assert_type(WorkspaceTask.id, dryv.Field[str])
assert_type(Task.workspace_id, dryv.Field[str])
assert_type(Storage("tasks").identity(Task.id), Storage)
assert_type(
    Storage("tasks").same("ParentWorkspace", through=Task.parent_id, match=(Task.workspace_id,)),
    Storage,
)

assert_type(dryv.Operation(output=Title), dryv.Operation[None, dryv.ValueOutput[str]])
assert_type(dryv.operation(output=Title), dryv.Operation[None, dryv.ValueOutput[str]])


assert_type(Type.ref(Title).nullable().array(), Type[list[str | None]])
assert_type(Token.alias(Brand.white), Token[Color])
assert_type(Approval.input(RequestPort.request), FlowValue[Request])
assert_type(Approval.input(RequestPort.request).field(Request.id), FlowValue[str])
assert_type(Call(Reserve).output(Reserve.output), FlowValue[Request])


def typed_query_values(row: QueryValue[str], args: Arguments) -> None:
    assert_type(args.field(Search.title), Argument[str])
    assert_type(row.equal(args.field(Search.title)), dryv.Predicate)


assert_type(Field(Title).array().nullable(), dryv.Field[list[str] | None])
assert_type(Field(Title).array().nullable(), dryv.Field[list[str] | None])

assert_type(
    dryv.bind(MoveTask.input.field(MoveTaskInput.task_id), dryv.Change.current(Task.id)),
    dryv.HookBinding,
)


def scalar_transaction_result(tx: dryv.Transaction[MoveTaskInput]) -> None:
    assert_type(tx.call("value", Operation(output=Title)), dryv.Value[str])
