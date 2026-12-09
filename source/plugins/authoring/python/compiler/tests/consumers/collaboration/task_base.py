"""Reusable abstract meaning; no table name or application implementation."""

from dryv.author.schema import Field, Schema
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage

from collaboration.values import TaskId, collaboration


@collaboration.schema("TaskBase", abstract=True)
class TaskBase(Schema):
    id = Field(TaskId).system()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage().identity(cls.id))
