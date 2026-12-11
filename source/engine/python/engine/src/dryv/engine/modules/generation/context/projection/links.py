from __future__ import annotations

from dataclasses import dataclass

from dryv.engine.contracts.generation.context.common import SemanticSubjectName
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.selection import (
    reference_name,
    subject_identity_from_ref,
)

from .models import ProjectedField, ProjectedObject, ProjectedScalar
from .naming import NameProjector
from .requests import RequestedField, requested_children


@dataclass(frozen=True, slots=True)
class SemanticLinkSource:
    id: str
    subject: SemanticSubjectName
    name: str


def semantic_link_source(ref: str) -> SemanticLinkSource:
    selected = subject_identity_from_ref(ref)
    if selected is not None:
        return SemanticLinkSource(
            id=ref,
            subject=selected.subject,
            name=selected.local_name,
        )

    prefixes: tuple[tuple[str, SemanticSubjectName], ...] = (
        ("#/applications/", "application"),
        ("#/groups/", "group"),
        ("#/features/", "feature"),
    )
    for prefix, subject in prefixes:
        if ref.startswith(prefix):
            return SemanticLinkSource(
                id=ref,
                subject=subject,
                name=reference_name(ref),
            )
    raise ValueError(f"unsupported semantic reference {ref!r}")


def project_semantic_link(
    source: SemanticLinkSource,
    request: RequestedField,
    names: NameProjector,
) -> ProjectedObject:
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("semantic-link")):
        if child.name == "id":
            fields.append(ProjectedField("id", ProjectedScalar(source.id)))
        elif child.name == "subject":
            fields.append(ProjectedField("subject", ProjectedScalar(source.subject)))
        elif child.name == "name":
            fields.append(ProjectedField("name", names.project(source.name, child)))
        else:
            raise ValueError(f"unsupported SemanticLinkContext field {child.name!r}")
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))
