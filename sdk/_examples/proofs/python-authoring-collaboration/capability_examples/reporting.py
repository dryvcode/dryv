"""Typed reporting contracts with reverse selections, computation and pagination."""

from authoring_preview import dryv
from authoring_preview.query import Parameter, Parameters
from authoring_preview.read import Read, Shape, column, computed, count, reverse, shape
from authoring_preview.schema.role import ENTITY

reporting = dryv.Group("reporting")
Id = reporting.property("Id", dryv.Property.string.uuid())
Text = reporting.property("Text", dryv.Property.string())
Count = reporting.property("Count", dryv.Property.number.int64().range(min=0))


class Database(dryv.Stores):
    main = dryv.Store("main")


@reporting.schema("Workspace", role=ENTITY)
class Workspace(dryv.Schema):
    id = dryv.Field(Id)
    name = dryv.Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("workspaces"))


@reporting.schema("Task", role=ENTITY)
class Task(dryv.Schema):
    id = dryv.Field(Id)
    workspace = dryv.Field(Id)
    title = dryv.Field(Text)
    priority = dryv.Field(Count)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("tasks"))

    @classmethod
    def relations(cls) -> tuple[dryv.Relation, ...]:
        return (dryv.relation(cls.workspace, Workspace.id),)


class TaskContext(dryv.Context):
    record = dryv.slot(Task)


PriorityScore = reporting.computation(
    "PriorityScore",
    contexts=TaskContext,
    output=Count,
    build=lambda context: dryv.expression.add(
        context.field(TaskContext.record).field(Task.priority), dryv.expression.value(1)
    ),
)


class Search(Parameters):
    title = Parameter(Text)
    limit = Parameter(Count)
    offset = Parameter(Count)
    after = Parameter(Id, optional=True)


@shape(source=Task)
class TaskRow(Shape):
    id = column(Task.id)
    title = column(Task.title)
    score = computed(PriorityScore)


@shape(source=Workspace)
class WorkspaceRow(Shape):
    id = column(Workspace.id)
    tasks = reverse(Task.workspace, TaskRow).order(lambda row: (row.field(Task.id).order(),))
    task_count = count(Task.workspace, target=Task, value=Count, reverse=True)


Tasks = reporting.read(
    "Tasks",
    Read(Task)
    .params(Search)
    .where(lambda row, args: (row.field(Task.title).equal(args.field(Search.title)),))
    .select(TaskRow)
    .order(lambda row: (row.field(Task.id).order(),))
    .page(limit=Search.limit, offset=Search.offset, maximum=100),
)
NextTasks = reporting.read(
    "NextTasks",
    Read(Task)
    .params(Search)
    .select(TaskRow)
    .order(lambda row: (row.field(Task.id).order(),))
    .keyset(limit=Search.limit, after=(Search.after,), maximum=100),
)
Workspaces = reporting.read("Workspaces", Read(Workspace).select(WorkspaceRow))
app = dryv.App("reporting").groups(reporting).stores(Database)
