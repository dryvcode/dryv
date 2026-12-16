"""Absent ports express absence, without placeholder schemas."""

from dryv.author.http import Http, named, respond
from dryv.author.http.status import OK
from dryv.author.operation import OperationValue as Operation
from dryv.author.operation import helpers as oh
from dryv.author.schema import Field, Schema

from collaboration.behavior import WorkspaceMember
from collaboration.models import TaskKey
from collaboration.values import TaskId, Title, WorkspaceId, collaboration

# These are implementation contracts, not executable handlers.
Signal = collaboration.operation("Signal", Operation())
ReceiveTask = collaboration.operation("ReceiveTask", Operation(input=TaskKey))
ProvideTaskKey = collaboration.operation("ProvideTaskKey", Operation(output=TaskKey))


@collaboration.schema("TaskLookupInput")
class TaskLookupInput(Schema):
    task_id = Field(TaskId)
    claimed_workspace_id = Field(WorkspaceId)
    trace = Field(Title)


LookupTask = Operation(input=TaskLookupInput, output=TaskKey).requires(WorkspaceMember)
LookupTask.facets(
    oh.Facets(
        http=Http.get("/tasks/{task_id}")
        .input(
            query=TaskLookupInput.claimed_workspace_id,
            headers=named(TaskLookupInput.trace, "X-Trace"),
        )
        .output(LookupTask.output, respond(OK))
    )
)
collaboration.feature("TaskLookup").operation("LookupTask", LookupTask)
