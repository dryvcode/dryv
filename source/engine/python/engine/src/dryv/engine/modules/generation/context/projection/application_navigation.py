from dryv.engine.contracts.semantic.composition.application import Application, ApplicationRelay
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .naming import NameProjector
from .requests import RequestedField, requested_children


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def project_destinations(
    source: Application, request: RequestedField, names: NameProjector
) -> ProjectedCollection:
    items = []
    for name, destination in sorted(source.destinations.items()):
        fields = []
        for child in requested_children(request, ContextTypeRef("application-destination")):
            if child.name == "name":
                fields.append(ProjectedField("name", names.project(name, child)))
            elif child.name == "view":
                fields.append(
                    ProjectedField(
                        "view",
                        project_semantic_link(
                            semantic_link_source(destination.view.ref), child, names
                        ),
                    )
                )
            elif child.name == "presentation":
                value = (
                    ProjectedNull()
                    if destination.presentation is None
                    else ProjectedScalar(destination.presentation)
                )
                fields.append(ProjectedField("presentation", value))
        items.append(_object(fields))
    return ProjectedCollection(tuple(items))


def project_transitions(
    source: Application, request: RequestedField, names: NameProjector
) -> ProjectedCollection:
    items = []
    for name, transition in sorted(source.transitions.items()):
        fields = []
        for child in requested_children(request, ContextTypeRef("application-transition")):
            if child.name in {"name", "source", "target"}:
                value = {"name": name, "source": transition.source, "target": transition.target}[
                    child.name
                ]
                fields.append(ProjectedField(child.name, names.project(value, child)))
            elif child.name == "operation":
                projected_operation = (
                    ProjectedNull()
                    if transition.operation is None
                    else project_semantic_link(
                        semantic_link_source(transition.operation.ref), child, names
                    )
                )
                fields.append(ProjectedField("operation", projected_operation))
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(transition.kind)))
        items.append(_object(fields))
    return ProjectedCollection(tuple(items))


def project_relay(
    relay: ApplicationRelay, request: RequestedField, names: NameProjector
) -> ProjectedObject:
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("application-relay")):
        if child.name == "policies":
            fields.append(
                ProjectedField(
                    "policies",
                    ProjectedCollection(
                        tuple(
                            project_semantic_link(semantic_link_source(policy.ref), child, names)
                            for policy in relay.policies
                        )
                    ),
                )
            )
        elif child.name == "approvals":
            fields.append(
                ProjectedField(
                    "approvals",
                    ProjectedNull()
                    if relay.approvals is None
                    else ProjectedScalar(relay.approvals),
                )
            )
        elif child.name == "streams":
            fields.append(ProjectedField("streams", ProjectedScalar(relay.streams)))
        elif child.name == "expiry_seconds":
            fields.append(
                ProjectedField(
                    "expiry_seconds",
                    ProjectedNull()
                    if relay.expiry is None
                    else ProjectedScalar(relay.expiry.seconds),
                )
            )
        else:
            ref = relay.application if child.name == "application" else relay.operation
            fields.append(
                ProjectedField(
                    child.name, project_semantic_link(semantic_link_source(ref.ref), child, names)
                )
            )
    return _object(fields)


def project_connections(
    source: Application, request: RequestedField, names: NameProjector
) -> ProjectedCollection:
    if request.name == "relays":
        return ProjectedCollection(
            tuple(project_relay(item, request, names) for item in source.relays or ())
        )
    if request.name == "stores":
        items = []
        for access in sorted(source.stores, key=lambda access: access.store.ref):
            fields = []
            for child in requested_children(request, ContextTypeRef("application-store")):
                value = (
                    access.store.ref.removeprefix("#/stores/")
                    if child.name == "name"
                    else access.read
                    if child.name == "read"
                    else access.write
                )
                fields.append(ProjectedField(child.name, ProjectedScalar(value)))
            items.append(_object(fields))
        return ProjectedCollection(tuple(items))
    if request.name == "provides":
        return ProjectedCollection(
            tuple(
                project_semantic_link(semantic_link_source(ref.ref), request, names)
                for ref in source.provides
            )
        )
    items = []
    for connection in source.consumes:
        fields = []
        for child in requested_children(request, ContextTypeRef("application-connection")):
            reference = (
                connection.application if child.name == "application" else connection.operation
            )
            fields.append(
                ProjectedField(
                    child.name,
                    project_semantic_link(semantic_link_source(reference.ref), child, names),
                )
            )
        items.append(_object(fields))
    return ProjectedCollection(tuple(items))
