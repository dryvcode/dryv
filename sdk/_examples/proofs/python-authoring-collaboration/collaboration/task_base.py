"""Reusable abstract meaning; no table name or application implementation."""

from authoring_preview.schema import Field, Schema
from authoring_preview.schema import helpers as sh
from authoring_preview.storage import Storage
from collaboration.values import TaskId, collaboration


@collaboration.schema("TaskBase", abstract=True)
class TaskBase(Schema):
    id = Field(TaskId).system()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage().identity(cls.id))
