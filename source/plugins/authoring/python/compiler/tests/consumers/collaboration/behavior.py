"""Operation contracts and a symbolic transaction, not executable application handlers."""

from dryv.author.context import Context, expression, slot
from dryv.author.facets import RestOf
from dryv.author.http import Http
from dryv.author.http.status import CONFLICT, FORBIDDEN, NOT_FOUND, OK
from dryv.author.operation import OperationValue as Operation
from dryv.author.operation import helpers as oh
from dryv.author.operation.participation import PARTICIPANT
from dryv.author.read import Read, Shape, column, related, shape
from dryv.author.transaction import Result, Transaction, bind, result
from dryv.author.transaction.isolation import SERIALIZABLE

from collaboration.models import Membership, MoveTaskInput, ParentChange, Task, TaskKey, User
from collaboration.values import UserId, WorkspaceId, collaboration


class MemberContext(Context):
    workspace_id = slot(WorkspaceId)
    user_id = slot(UserId)


WorkspaceMember = collaboration.policy("WorkspaceMember", provides=MemberContext)
Forbidden = collaboration.failure("Forbidden", "workspace_forbidden")
TaskMissing = collaboration.failure("TaskMissing", "task_missing")
InvalidParent = collaboration.failure("InvalidParent", "invalid_parent")


@shape(source=User)
class UserView(Shape):
    display_name = column(User.display_name)


@shape(source=Membership)
class AssigneeView(Shape):
    user = related(Membership.user_id, UserView)


@shape(source=Task)
class TaskView(Shape):
    id = column(Task.id)
    title = column(Task.title)
    assignee = related(Task.assignee_id, AssigneeView)


TaskList = collaboration.read("TaskList", Read(Task).most(100).select(TaskView))

# This is a declared extension point. A selected implementation must update the row,
# enforce the tenant selector and storage constraints, and map failures explicitly.
# No handler or SQL implementation is fabricated by this authoring prototype.
ChangeTaskParent = collaboration.operation(
    "ChangeTaskParent",
    Operation(input=ParentChange, output=TaskKey)
    .requires(WorkspaceMember)
    .failures(TaskMissing, InvalidParent)
    .effects(reads=True, writes=True, transaction=PARTICIPANT),
)


class WorkspaceCheck(Context):
    request = slot(MoveTaskInput)
    authorized_workspace = slot(WorkspaceId)


InAuthorizedWorkspace = collaboration.expression(
    "InAuthorizedWorkspace",
    contexts=WorkspaceCheck,
    build=lambda context: expression.equal(
        context.field(WorkspaceCheck.request).field(MoveTaskInput.workspace_id),
        context.field(WorkspaceCheck.authorized_workspace),
    ),
)


def move_task(tx: Transaction[MoveTaskInput]) -> Result[TaskKey]:
    tx.require(
        InAuthorizedWorkspace,
        Forbidden,
        bind(WorkspaceCheck.request, tx.input),
        bind(
            WorkspaceCheck.authorized_workspace,
            tx.policy(WorkspaceMember, MemberContext.workspace_id),
        ),
    )
    changed = tx.call(
        "changed",
        ChangeTaskParent,
        bind(ParentChange.task_id, tx.input.field(MoveTaskInput.task_id)),
        bind(ParentChange.workspace_id, tx.input.field(MoveTaskInput.workspace_id)),
        bind(ParentChange.parent_id, tx.input.field(MoveTaskInput.new_parent_id)),
    )
    return result(TaskKey, bind(TaskKey.id, changed.field(TaskKey.id)))


MoveTaskPlan = collaboration.transaction(
    "MoveTaskPlan",
    isolation=SERIALIZABLE,
    input=MoveTaskInput,
    output=TaskKey,
    steps=move_task,
)
MoveTask = (
    Operation(input=MoveTaskInput, output=TaskKey)
    .requires(WorkspaceMember)
    .failures(Forbidden, TaskMissing, InvalidParent)
)
MoveTask.query(MoveTaskPlan)
tasks = collaboration.feature("Tasks")
tasks.operation("MoveTask", MoveTask)
MoveTask.facets(
    oh.Facets(
        http=Http.post("/tasks/move")
        .req(body=RestOf(MoveTaskInput))
        .res(OK)
        .failure(Forbidden, status=FORBIDDEN)
        .failure(TaskMissing, status=NOT_FOUND)
        .failure(InvalidParent, status=CONFLICT),
    )
)
