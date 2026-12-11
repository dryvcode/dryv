"""The `unit` root: the generated unit (code destination) and its merged dependencies."""

from __future__ import annotations

from dryv.engine.modules.generation.context.models import ContextTypeRef

from .models import ProjectedCollection, ProjectedField, ProjectedObject, ProjectedScalar
from .requests import RequestedField, RequestedRoot, requested_children
from .session import ProjectionSession, _pack_document, _shared_inputs
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def project_unit(
    session: ProjectionSession, request: RequestedRoot | RequestedField
) -> ProjectedObject:
    """The current file's generated unit: its destination and merged dependencies."""

    current = session.pack
    merged: dict[str, dict[str, str]] = {"runtime": {}, "dev": {}}
    shared = _shared_inputs(session.project, session.plan)
    for pack in sorted(session.plan.packs, key=lambda item: item.activation):
        if pack.destination_name != current.destination_name:
            continue
        declared = _pack_document(shared, pack).dependencies.model_dump()
        for scope in ("runtime", "dev"):
            for name, version in (declared.get(scope) or {}).items():
                previous = merged[scope].setdefault(name, version)
                if previous != version:
                    raise ContextProjectionError(
                        "context.projection.dependency_conflict",
                        f"{scope} dependency {name!r} is declared as {previous!r} and "
                        f"{version!r} in unit {current.destination_name!r}",
                    )
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("unit")):
        if child.name == "destination":
            fields.append(ProjectedField("destination", ProjectedScalar(current.destination_name)))
        elif child.name == "dependencies":
            groups: list[ProjectedField] = []
            for scope_request in requested_children(child, ContextTypeRef("unit-dependencies")):
                items = []
                for name, version in sorted(merged[scope_request.name].items()):
                    item: list[ProjectedField] = []
                    for leaf in requested_children(
                        scope_request, ContextTypeRef("unit-dependency")
                    ):
                        value = name if leaf.name == "name" else version
                        item.append(ProjectedField(leaf.name, ProjectedScalar(value)))
                    items.append(_object(item))
                groups.append(ProjectedField(scope_request.name, ProjectedCollection(tuple(items))))
            fields.append(ProjectedField("dependencies", _object(groups)))
    return _object(fields)
