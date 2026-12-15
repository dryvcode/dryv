from __future__ import annotations

from dryv.engine.contracts.semantic import SemanticMetadata
from dryv.engine.contracts.semantic.composition.application import (
    CliSurface,
    DesktopSurface,
    EmbeddedSurface,
    MobileSurface,
    WebSurface,
)
from dryv.engine.contracts.semantic.foundation.refs import ViewContextRef
from dryv.engine.contracts.semantic.interfaces.experience import (
    CollectPart,
    InvokePart,
    OperationInputBinding,
    Part,
    PresentPart,
    View,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from . import experience_metadata
from .behavior import BehaviorProjector
from .experience_surface import ExperienceSurfaceProjector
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
from .session import ProjectionSession
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


class ExperienceProjector(ExperienceSurfaceProjector):
    def __init__(
        self,
        session: ProjectionSession,
        names: NameProjector,
        behavior: BehaviorProjector,
    ) -> None:
        self.session = session
        self.names = names
        self.behavior = behavior

    def project_subject(
        self,
        identity: SubjectIdentity,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        indexed = self.session.semantic.selection.resolve(identity)
        if identity.subject == "view" and isinstance(indexed.item, View):
            return self.project_view(identity, indexed.item, request)
        if identity.subject == "view.part" and isinstance(
            indexed.item, (PresentPart, CollectPart, InvokePart)
        ):
            return self.project_view_part(identity, indexed.item, request)
        if identity.subject == "surface" and isinstance(
            indexed.item,
            (WebSurface, MobileSurface, DesktopSurface, CliSurface, EmbeddedSurface),
        ):
            return self.project_surface(identity, indexed.item, request)
        raise ContextProjectionError(
            "context.projection.subject_unsupported",
            f"experience subject {identity.subject!r} is unsupported",
        )

    def _owned_metadata(
        self,
        identity: SubjectIdentity,
        metadata: SemanticMetadata,
        description: str | None,
        request: RequestedRoot | RequestedField,
        context_type: str,
    ) -> tuple[list[ProjectedField], set[str]]:
        return experience_metadata._owned_metadata(
            self, identity, metadata, description, request, context_type
        )

    def project_view(
        self,
        identity: SubjectIdentity,
        source: View,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("view"))
        fields, handled = self._owned_metadata(
            identity, source, source.description, request, "view"
        )
        for child in children:
            if child.name in handled:
                continue
            if child.name == "context":
                items = []
                for name, value in sorted(source.context.items()):
                    context_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("named-value")):
                        if requested.name == "name":
                            context_fields.append(
                                ProjectedField("name", self.names.project(name, requested))
                            )
                        elif requested.name == "value":
                            context_fields.append(
                                ProjectedField(
                                    "value",
                                    project_semantic_link(
                                        semantic_link_source(value.ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                    items.append(_object(context_fields))
                fields.append(ProjectedField("context", ProjectedCollection(tuple(items))))
            elif child.name == "parts":
                items = []
                for name in source.part_order or sorted(source.parts):
                    part = source.parts[name]
                    part_identity = SubjectIdentity(
                        subject="view.part",
                        ref=identity.ref,
                        part=name,
                    )
                    items.append(self.project_view_part(part_identity, part, child))
                fields.append(ProjectedField("parts", ProjectedCollection(tuple(items))))
            elif child.name == "presentations":
                items = []
                for name, presentation in sorted(source.presentations.items()):
                    presentation_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("view-presentation")):
                        if requested.name == "name":
                            presentation_fields.append(
                                ProjectedField("name", self.names.project(name, requested))
                            )
                        elif requested.name == "surface":
                            presentation_fields.append(
                                ProjectedField(
                                    "surface",
                                    project_semantic_link(
                                        semantic_link_source(presentation.surface.ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                        elif requested.name == "layout":
                            presentation_fields.append(
                                ProjectedField(
                                    "layout",
                                    ProjectedNull()
                                    if presentation.layout is None
                                    else ProjectedScalar(presentation.layout),
                                )
                            )
                        elif requested.name == "peers":
                            presentation_fields.append(
                                ProjectedField(
                                    "peers",
                                    ProjectedCollection(
                                        tuple(
                                            project_semantic_link(
                                                semantic_link_source(peer.ref),
                                                requested,
                                                self.names,
                                            )
                                            for peer in presentation.peers or []
                                        )
                                    ),
                                )
                            )
                    items.append(_object(presentation_fields))
                fields.append(ProjectedField("presentations", ProjectedCollection(tuple(items))))
            else:
                self._unsupported("ViewContext", child.name)
        return _object(fields)

    def project_view_part(
        self,
        identity: SubjectIdentity,
        source: Part,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("view-part"))
        fields, handled = self._owned_metadata(
            identity, source, source.description, request, "view-part"
        )
        for child in children:
            if child.name in handled:
                continue
            if child.name == "view":
                fields.append(
                    ProjectedField(
                        "view",
                        project_semantic_link(
                            semantic_link_source(identity.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "present":
                fields.append(
                    ProjectedField(
                        "present",
                        self._project_present(source, child)
                        if isinstance(source, PresentPart)
                        else ProjectedNull(),
                    )
                )
            elif child.name == "collect":
                fields.append(
                    ProjectedField(
                        "collect",
                        self._project_collect(source, child)
                        if isinstance(source, CollectPart)
                        else ProjectedNull(),
                    )
                )
            elif child.name == "invoke":
                fields.append(
                    ProjectedField(
                        "invoke",
                        self._project_invoke(source, child)
                        if isinstance(source, InvokePart)
                        else ProjectedNull(),
                    )
                )
            else:
                self._unsupported("ViewPartContext", child.name)
        return _object(fields)

    def _project_present(self, source: PresentPart, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("present-part")):
            if child.name == "collection":
                fields.append(
                    ProjectedField(
                        "collection",
                        ProjectedNull()
                        if source.collection is None
                        else ProjectedScalar(source.collection),
                    )
                )
            elif child.name == "context":
                fields.append(
                    ProjectedField("context", self._project_input_bindings(source.context, child))
                )
            elif child.name == "source":
                source_fields: list[ProjectedField] = []
                for requested in requested_children(child, ContextTypeRef("present-source")):
                    if requested.name == "port":
                        source_fields.append(
                            ProjectedField(
                                "port",
                                self.behavior.project_operation_port_link(
                                    source.source.port, requested
                                ),
                            )
                        )
                    elif requested.name == "select":
                        source_fields.append(
                            ProjectedField(
                                "select",
                                ProjectedCollection(
                                    tuple(
                                        self._semantic_path(path, requested)
                                        for path in source.source.select or []
                                    )
                                ),
                            )
                        )
                fields.append(ProjectedField("source", _object(source_fields)))
        return _object(fields)

    def _project_collect(self, source: CollectPart, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("collect-part")):
            if child.name == "flow":
                fields.append(
                    ProjectedField(
                        "flow",
                        ProjectedNull() if source.flow is None else ProjectedScalar(source.flow),
                    )
                )
                continue
            if child.name != "target":
                continue
            target_fields: list[ProjectedField] = []
            for requested in requested_children(child, ContextTypeRef("collect-target")):
                if requested.name == "port":
                    target_fields.append(
                        ProjectedField(
                            "port",
                            self.behavior.project_operation_port_link(
                                source.target.port, requested
                            ),
                        )
                    )
                elif requested.name == "collect":
                    target_fields.append(
                        ProjectedField(
                            "collect",
                            ProjectedCollection(
                                tuple(
                                    self._semantic_path(path, requested)
                                    for path in source.target.collect or []
                                )
                            ),
                        )
                    )
                elif requested.name == "context":
                    items = []
                    for binding in source.target.context or []:
                        item_fields: list[ProjectedField] = []
                        for binding_request in requested_children(
                            requested, ContextTypeRef("context-binding")
                        ):
                            if binding_request.name == "path":
                                item_fields.append(
                                    ProjectedField(
                                        "path",
                                        self._semantic_path(binding.path, binding_request),
                                    )
                                )
                            elif binding_request.name == "source":
                                item_fields.append(
                                    ProjectedField(
                                        "source",
                                        self._view_context_link(binding.source, binding_request),
                                    )
                                )
                        items.append(_object(item_fields))
                    target_fields.append(
                        ProjectedField("context", ProjectedCollection(tuple(items)))
                    )
            fields.append(ProjectedField("target", _object(target_fields)))
        return _object(fields)

    def _project_invoke(self, source: InvokePart, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("invoke-part")):
            if child.name == "emphasis":
                fields.append(
                    ProjectedField(
                        "emphasis",
                        ProjectedNull()
                        if source.emphasis is None
                        else ProjectedScalar(source.emphasis),
                    )
                )
            elif child.name == "operation":
                fields.append(
                    ProjectedField(
                        "operation",
                        project_semantic_link(
                            semantic_link_source(source.operation.ref),
                            child,
                            self.names,
                        ),
                    )
                )
            elif child.name == "context":
                fields.append(
                    ProjectedField("context", self._project_input_bindings(source.context, child))
                )
        return _object(fields)

    def _project_input_bindings(
        self,
        bindings: list[OperationInputBinding] | None,
        request: RequestedField,
    ) -> ProjectedCollection:
        """View context values that supply an Operation's input fields (Present and Invoke Parts)."""
        items = []
        for binding in bindings or []:
            item_fields: list[ProjectedField] = []
            for requested in requested_children(request, ContextTypeRef("operation-input-binding")):
                if requested.name == "target":
                    item_fields.append(
                        ProjectedField(
                            "target",
                            self.behavior.project_operation_port_link(binding.target, requested),
                        )
                    )
                elif requested.name == "source":
                    item_fields.append(
                        ProjectedField(
                            "source",
                            self._view_context_link(binding.source, requested),
                        )
                    )
            items.append(_object(item_fields))
        return ProjectedCollection(tuple(items))

    def _view_context_link(
        self,
        source: ViewContextRef,
        request: RequestedField,
    ) -> ProjectedObject:
        key = source.ref.removeprefix("#/views/")
        view = self.session.ir.views.get(key)
        if view is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"view reference {source.ref!r} does not resolve",
            )
        value = view.context.get(source.context)
        if value is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                (f"view context {source.context!r} is unavailable on {source.ref!r}"),
            )
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("view-context-value-link")):
            if child.name == "view":
                fields.append(
                    ProjectedField(
                        "view",
                        project_semantic_link(semantic_link_source(source.ref), child, self.names),
                    )
                )
            elif child.name == "name":
                fields.append(ProjectedField("name", self.names.project(source.context, child)))
            elif child.name == "value":
                fields.append(
                    ProjectedField(
                        "value",
                        project_semantic_link(semantic_link_source(value.ref), child, self.names),
                    )
                )
        return _object(fields)

    def _semantic_path(self, source: list[str], request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("semantic-path")):
            if child.name == "segments":
                fields.append(
                    ProjectedField(
                        "segments",
                        ProjectedCollection(tuple(ProjectedScalar(item) for item in source)),
                    )
                )
            elif child.name == "dotted":
                fields.append(ProjectedField("dotted", ProjectedScalar(".".join(source))))
            elif child.name == "snake":
                snake = ".".join(self.names.value(item, "snake") for item in source)
                fields.append(ProjectedField("snake", ProjectedScalar(snake)))
        return _object(fields)
