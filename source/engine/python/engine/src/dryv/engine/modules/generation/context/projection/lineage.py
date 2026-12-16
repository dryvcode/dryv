"""The `extends` and `lineage` fields: the base a concept extends and its parents, nearest first."""

from __future__ import annotations

from .links import project_semantic_link, semantic_link_source
from .models import ProjectedCollection, ProjectedField, ProjectedNull
from .naming import NameProjector
from .requests import RequestedField
from .session import ProjectionSession


def project_lineage(
    session: ProjectionSession,
    names: NameProjector,
    ref: str,
    child: RequestedField,
) -> ProjectedField | None:
    """The projected `extends` or `lineage` field of the concept at `ref`, or None for others."""
    chain = session.semantic.lineage.get(ref, ())
    if child.name == "extends":
        return ProjectedField(
            "extends",
            ProjectedNull()
            if not chain
            else project_semantic_link(semantic_link_source(chain[0]), child, names),
        )
    if child.name == "lineage":
        return ProjectedField(
            "lineage",
            ProjectedCollection(
                tuple(
                    project_semantic_link(semantic_link_source(item), child, names)
                    for item in chain
                )
            ),
        )
    return None
