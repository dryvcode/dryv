"""Explicit canonical projection purposes."""

from authoring_preview.vocabulary import ProjectionPurpose

READ = ProjectionPurpose.READ
CREATE = ProjectionPurpose.CREATE
EDIT = ProjectionPurpose.EDIT
QUERY = ProjectionPurpose.QUERY
CUSTOM = ProjectionPurpose.CUSTOM

__all__ = ["CREATE", "CUSTOM", "EDIT", "QUERY", "READ"]
