"""A second abstract ancestor contributes workspace fields and a reusable storage rule."""

from authoring_preview.schema import Field, Relation, relation
from authoring_preview.schema import helpers as sh
from authoring_preview.storage import Storage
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
