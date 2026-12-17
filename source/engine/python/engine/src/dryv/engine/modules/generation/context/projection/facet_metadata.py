"""`tags`, `roles` and `notes` of a facet, as a pack reads them."""

from __future__ import annotations

from dryv.engine.contracts.semantic.foundation.common import RoledMetadata

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .requests import RequestedField


def facet_metadata_field(
    source: RoledMetadata | None, child: RequestedField
) -> ProjectedField | None:
    """The requested `tags`, `roles` or `notes` field of a facet; none for any other name."""
    if child.name not in ("tags", "roles", "notes"):
        return None
    if child.name == "notes":
        items: list[ProjectedValue] = []
        for note in [] if source is None else source.notes or []:
            members = {"kind": note.kind, "text": note.text}
            items.append(
                ProjectedObject(
                    tuple(
                        ProjectedField(requested.name, ProjectedScalar(members[requested.name]))
                        for requested in sorted(child.children, key=lambda item: item.name)
                        if requested.name in members
                    )
                )
            )
        return ProjectedField("notes", ProjectedCollection(tuple(items)))
    values = [] if source is None else (source.tags if child.name == "tags" else source.roles)
    return ProjectedField(
        child.name, ProjectedCollection(tuple(ProjectedScalar(item) for item in values or []))
    )
