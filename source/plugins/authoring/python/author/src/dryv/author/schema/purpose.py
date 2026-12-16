"""Explicit canonical projection purposes."""

from dryv.author.contracts.foundation.vocabulary import ProjectionPurpose

READ = ProjectionPurpose.READ
CREATE = ProjectionPurpose.CREATE
EDIT = ProjectionPurpose.EDIT
FIND = ProjectionPurpose.FIND
CUSTOM = ProjectionPurpose.CUSTOM

__all__ = ["CREATE", "CUSTOM", "EDIT", "FIND", "READ"]
