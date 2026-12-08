"""A second abstract ancestor contributes workspace fields and a reusable storage rule."""

from dryv.author.schema import Field, Relation, relation
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage

from collaboration.task_base import TaskBase
from collaboration.values import WorkspaceId, collaboration


@collaboration.schema("WorkspaceTask", abstract=True)
class WorkspaceTask(TaskBase):
    workspace_id = Field(WorkspaceId)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage().unique(cls.id, cls.workspace_id))

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        # Resolve this cross-module target after all declarations have been registered.
        from collaboration.models import Workspace

        return (relation(cls.workspace_id, Workspace.id),)
