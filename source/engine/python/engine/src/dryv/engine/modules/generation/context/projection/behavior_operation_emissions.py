"""The Events an Operation emits, each with its payload, as a pack reads them."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .behavior_base import _object
from .links import project_semantic_link, semantic_link_source
from .models import ProjectedCollection, ProjectedField, ProjectedNull, ProjectedObject
from .naming import NameProjector
from .ports import SemanticProjectionPort
from .requests import RequestedField, requested_children


def project_emissions(
    ir: DryvIR,
    names: NameProjector,
    semantic: SemanticProjectionPort,
    source: Operation,
    request: RequestedField,
) -> ProjectedCollection:
    items: list[ProjectedObject] = []
    for item in source.emits:
        event = ir.events.get(item.ref.removeprefix("#/events/"))
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-emission")):
            if child.name == "event":
                link = project_semantic_link(semantic_link_source(item.ref), child, names)
                fields.append(ProjectedField("event", link))
            elif child.name == "payload":
                payload = None if event is None else event.payload
                fields.append(
                    ProjectedField(
                        "payload",
                        ProjectedNull()
                        if payload is None
                        else semantic.project_value_ref(payload, child),
                    )
                )
        items.append(_object(fields))
    return ProjectedCollection(tuple(items))
