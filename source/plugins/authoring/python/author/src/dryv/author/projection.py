"""Projection builders, derived-projection words and explicit registered schema handles."""

from dryv.author.contracts.foundation.vocabulary import ProjectionPurpose as ProjectionPurpose
from dryv.author.modules.schema.derivation import KEY as KEY
from dryv.author.modules.schema.derivation import drop as drop
from dryv.author.modules.schema.fields import ProjectionSchema as ProjectionSchema
from dryv.author.modules.schema.projection import Projection as Projection

READ = ProjectionPurpose.READ
CREATE = ProjectionPurpose.CREATE
EDIT = ProjectionPurpose.EDIT
FIND = ProjectionPurpose.FIND
CUSTOM = ProjectionPurpose.CUSTOM

__all__ = [
    "CREATE",
    "CUSTOM",
    "EDIT",
    "FIND",
    "KEY",
    "READ",
    "Projection",
    "ProjectionPurpose",
    "ProjectionSchema",
    "drop",
]
