"""Each schema owns its fields, facets, and relationships."""

from __future__ import annotations

from authoring_preview.query.filter import CONTAINS, EQUAL
from authoring_preview.schema import Field, Relation, Schema, relation
from authoring_preview.schema import helpers as sh
from authoring_preview.schema.purpose import READ
from authoring_preview.schema.role import ENTITY
from authoring_preview.storage import Storage
from collaboration.values import MembershipId, TaskId, Title, UserId, WorkspaceId, collaboration
from collaboration.workspace_task import WorkspaceTask


@collaboration.schema("User", role=ENTITY)
class User(Schema):
    id = Field(UserId).system()
    display_name = Field(Title)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("users"),
        )


@collaboration.schema("Workspace", role=ENTITY)
class Workspace(Schema):
    id = Field(WorkspaceId).system()
    name = Field(Title)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("workspaces"),
        )


@collaboration.schema("Membership", role=ENTITY)
class Membership(Schema):
    id = Field(MembershipId).system()
    workspace_id = Field(WorkspaceId)
    user_id = Field(UserId)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("memberships")
            .unique(cls.id, cls.workspace_id)
            .unique(cls.workspace_id, cls.user_id),
        )

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (
            relation(cls.workspace_id, Workspace.id),
            relation(cls.user_id, User.id),
        )


@collaboration.schema("Task", role=ENTITY)
class Task(WorkspaceTask):
    title = Field(Title).query(filter=(EQUAL, CONTAINS))
    parent_id = Field(TaskId).nullable()
    assignee_id = Field(MembershipId).nullable()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("tasks")
            .same("ParentWorkspace", through=cls.parent_id, match=(cls.workspace_id,))
            .references(
                "AssigneeWorkspace",
                through=cls.assignee_id,
                match=(cls.workspace_id, Membership.workspace_id),
            )
            .acyclic("TaskTree", field=cls.parent_id),
        )

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (
            relation(cls.parent_id, cls.id),
            relation(cls.assignee_id, Membership.id),
        )


@collaboration.schema("TaskDependency", role=ENTITY)
class TaskDependency(Schema):
    workspace_id = Field(WorkspaceId)
    task_id = Field(TaskId)
    prerequisite_id = Field(TaskId)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("task_dependencies")
            .identity(cls.task_id, cls.prerequisite_id)
            .references(
                "TaskWorkspace",
                through=cls.task_id,
                match=(cls.workspace_id, Task.workspace_id),
            )
            .references(
                "PrerequisiteWorkspace",
                through=cls.prerequisite_id,
                match=(cls.workspace_id, Task.workspace_id),
            ),
        )

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (
            relation(cls.workspace_id, Workspace.id),
            relation(cls.task_id, Task.id),
            relation(cls.prerequisite_id, Task.id),
        )


@collaboration.projection("TaskSummary", source=Task, purpose=READ)
class TaskSummary(Schema):
    id = Field.project(Task.id)
    title = Field.project(Task.title)


@collaboration.schema("MoveTaskInput")
class MoveTaskInput(Schema):
    task_id = Field(TaskId)
    workspace_id = Field(WorkspaceId)
    new_parent_id = Field(TaskId).nullable()


@collaboration.schema("TaskKey")
class TaskKey(Schema):
    id = Field(TaskId)


@collaboration.schema("ParentChange")
class ParentChange(Schema):
    task_id = Field(TaskId)
    workspace_id = Field(WorkspaceId)
    parent_id = Field(TaskId).nullable()
