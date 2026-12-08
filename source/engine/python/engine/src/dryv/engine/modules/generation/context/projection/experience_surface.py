from __future__ import annotations

from dryv.engine.contracts.semantic.composition.application import Surface
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .naming import NameProjector
from .requests import RequestedField, RequestedRoot, requested_children
from .semantic_base import project_semantic_metadata
from .session import ProjectionSession
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


class ExperienceSurfaceProjector:
    session: ProjectionSession
    names: NameProjector

    def project_surface(
        self,
        identity: SubjectIdentity,
        source: Surface,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("surface"))
        fields: list[ProjectedField] = []
        handled: set[str] = set()
        for child in children:
            if child.name == "id":
                fields.append(ProjectedField("id", ProjectedScalar(identity.stable_id)))
            elif child.name == "name":
                fields.append(
                    ProjectedField("name", self.names.project(identity.local_name, child))
                )
            elif child.name == "description":
                fields.append(
                    ProjectedField(
                        "description",
                        ProjectedNull()
                        if source.description is None
                        else ProjectedScalar(source.description),
                    )
                )
            elif child.name in {"tags", "explanations"}:
                fields.append(project_semantic_metadata(child.name, source, child))
            elif child.name == "group":
                fields.append(
                    ProjectedField(
                        "group",
                        ProjectedNull()
                        if source.group is None
                        else project_semantic_link(
                            semantic_link_source(source.group.ref),
                            child,
                            self.names,
                        ),
                    )
                )
            else:
                continue
            handled.add(child.name)

        for child in children:
            if child.name in handled:
                continue
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "views":
                links = []
                for key, view in sorted(self.session.ir.views.items()):
                    if any(
                        presentation.surface.ref == identity.ref
                        for presentation in view.presentations.values()
                    ):
                        links.append(
                            project_semantic_link(
                                semantic_link_source(f"#/views/{key}"),
                                child,
                                self.names,
                            )
                        )
                fields.append(ProjectedField("views", ProjectedCollection(tuple(links))))
            elif child.name == "applications":
                links = []
                for key, application in sorted(self.session.ir.applications.items()):
                    if any(item.ref == identity.ref for item in application.surfaces):
                        links.append(
                            project_semantic_link(
                                semantic_link_source(f"#/applications/{key}"),
                                child,
                                self.names,
                            )
                        )
                fields.append(ProjectedField("applications", ProjectedCollection(tuple(links))))
            else:
                self._unsupported("SurfaceContext", child.name)
        return _object(fields)

    def _unsupported(self, context: str, field: str) -> None:
        raise ContextProjectionError(
            "context.projection.unsupported",
            f"{context} field {field!r} is unsupported",
        )
