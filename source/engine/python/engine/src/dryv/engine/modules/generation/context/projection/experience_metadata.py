from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.engine.contracts.semantic import SemanticMetadata
from dryv.engine.contracts.semantic.interfaces.experience import (
    View,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .semantic_base import project_semantic_metadata

if TYPE_CHECKING:
    from .experience import ExperienceProjector


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _owned_metadata(
    self: ExperienceProjector,
    identity: SubjectIdentity,
    metadata: SemanticMetadata,
    description: str | None,
    request: RequestedRoot | RequestedField,
    context_type: str,
) -> tuple[list[ProjectedField], set[str]]:
    fields: list[ProjectedField] = []
    handled: set[str] = set()
    for child in requested_children(request, ContextTypeRef(context_type)):
        if child.name == "id":
            fields.append(ProjectedField("id", ProjectedScalar(identity.stable_id)))
        elif child.name == "name":
            fields.append(ProjectedField("name", self.names.project(identity.local_name, child)))
        elif child.name == "description":
            fields.append(
                ProjectedField(
                    "description",
                    ProjectedNull() if description is None else ProjectedScalar(description),
                )
            )
        elif child.name in {"tags", "explanations"}:
            fields.append(project_semantic_metadata(child.name, metadata, child))
        elif child.name == "role" and isinstance(metadata, View):
            fields.append(ProjectedField("role", _optional_role(metadata.role)))
        elif child.name == "group":
            group_ref = self.session.semantic.ownership.group_for(identity)
            fields.append(
                ProjectedField(
                    "group",
                    ProjectedNull()
                    if group_ref is None
                    else project_semantic_link(semantic_link_source(group_ref), child, self.names),
                )
            )
        elif child.name == "feature":
            feature_ref = self.session.semantic.ownership.feature_for(identity)
            fields.append(
                ProjectedField(
                    "feature",
                    ProjectedNull()
                    if feature_ref is None
                    else project_semantic_link(
                        semantic_link_source(feature_ref), child, self.names
                    ),
                )
            )
        else:
            continue
        handled.add(child.name)
    return fields, handled


def _optional_role(value: str | None) -> ProjectedValue:
    return ProjectedNull() if value is None else ProjectedScalar(value)
