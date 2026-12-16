from __future__ import annotations

from typing import NoReturn

from dryv.engine.contracts.semantic.behavior.operations import Event, Failure, Operation, Policy
from dryv.engine.contracts.semantic.behavior.workflows import Workflow
from dryv.engine.contracts.semantic.definitions.expressions import Expression
from dryv.engine.contracts.semantic.foundation.common import SemanticMetadata
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .lineage import project_lineage
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .naming import NameProjector
from .ports import SemanticProjectionPort
from .requests import RequestedField, RequestedRoot, requested_children
from .session import ProjectionSession
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _optional(value: str | int | float | bool | None) -> ProjectedValue:
    return ProjectedNull() if value is None else ProjectedScalar(value)


class BehaviorProjectionBase:
    def __init__(
        self,
        session: ProjectionSession,
        names: NameProjector,
        semantic: SemanticProjectionPort,
    ) -> None:
        self.session = session
        self.names = names
        self.semantic = semantic

    def _metadata(
        self,
        identity: SubjectIdentity,
        source: Policy | Failure | Event | Operation | Workflow | Expression,
        request: RequestedRoot | RequestedField,
        context_type: str,
    ) -> tuple[list[ProjectedField], set[str]]:
        fields: list[ProjectedField] = []
        handled: set[str] = set()
        for child in requested_children(request, ContextTypeRef(context_type)):
            if child.name == "id":
                fields.append(ProjectedField("id", ProjectedScalar(identity.stable_id)))
            elif child.name == "name":
                fields.append(
                    ProjectedField("name", self.names.project(identity.local_name, child))
                )
            elif child.name == "role" and isinstance(source, (Policy, Event, Workflow)):
                fields.append(ProjectedField("role", _optional(source.role)))
            elif child.name == "description":
                description = (
                    source.description
                    if isinstance(source, (Policy, Failure, Event, Operation, Workflow, Expression))
                    else None
                )
                fields.append(ProjectedField("description", _optional(description)))
            elif child.name == "tags":
                if not isinstance(source, SemanticMetadata):
                    self._gap(identity, "tags")
                fields.append(
                    ProjectedField(
                        "tags",
                        ProjectedCollection(
                            tuple(ProjectedScalar(tag) for tag in source.tags or [])
                        ),
                    )
                )
            elif child.name == "roles":
                fields.append(
                    ProjectedField(
                        "roles",
                        ProjectedCollection(
                            tuple(
                                ProjectedScalar(role)
                                for role in getattr(source, "roles", None) or []
                            )
                        ),
                    )
                )
            elif child.name == "notes":
                if not isinstance(source, SemanticMetadata):
                    self._gap(identity, "notes")
                items: list[ProjectedValue] = []
                for explanation in source.notes or []:
                    item_fields: list[ProjectedField] = []
                    for requested in child.children:
                        if requested.name == "kind":
                            item_fields.append(
                                ProjectedField("kind", ProjectedScalar(explanation.kind))
                            )
                        elif requested.name == "text":
                            item_fields.append(
                                ProjectedField("text", ProjectedScalar(explanation.text))
                            )
                    items.append(_object(item_fields))
                fields.append(ProjectedField("notes", ProjectedCollection(tuple(items))))
            elif child.name in ("extends", "lineage") and isinstance(source, Operation):
                if line := project_lineage(self.session, self.names, identity.ref, child):
                    fields.append(line)
            elif child.name == "group":
                group_ref = self.session.semantic.ownership.group_for(identity)
                fields.append(
                    ProjectedField(
                        "group",
                        ProjectedNull()
                        if group_ref is None
                        else project_semantic_link(
                            semantic_link_source(group_ref), child, self.names
                        ),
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

    def _gap(self, identity: SubjectIdentity, field: str) -> NoReturn:
        raise ContextProjectionError(
            "context.projection.runtime_gap",
            f"current Runtime IR does not represent {field!r} for {identity.subject}",
            path=f"{identity.stable_id}.{field}",
        )

    def _unsupported(self, context: str, field: str) -> None:
        raise ContextProjectionError(
            "context.projection.unsupported",
            f"{context} field {field!r} is unsupported",
        )
