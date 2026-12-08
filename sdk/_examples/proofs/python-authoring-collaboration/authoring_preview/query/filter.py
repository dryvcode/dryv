"""Direct typed enum values; importing these adds no declarations or defaults."""

from authoring_preview.vocabulary import StringFilter

EQUAL = StringFilter.EQUAL
CONTAINS = StringFilter.CONTAINS
PREFIX = StringFilter.PREFIX

__all__ = ["CONTAINS", "EQUAL", "PREFIX"]
