"""The `rpc` facet of an Operation as a pack reads it."""

from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.operations import rpc_method

from .behavior_base import _object
from .facet_metadata import facet_metadata_field
from .models import ProjectedField, ProjectedNull, ProjectedScalar, ProjectedValue
from .requests import RequestedField, requested_children


def project_rpc(
    identity: SubjectIdentity,
    source: Operation,
    request: RequestedField,
) -> ProjectedValue:
    method = rpc_method(identity.ref.removeprefix("#/operations/"), source)
    if method is None:
        return ProjectedNull()
    children = requested_children(request, ContextTypeRef("rpc-facet"))
    facet = source.facets.rpc if source.facets is not None else None
    fields: list[ProjectedField] = []
    for child in children:
        if (metadata := facet_metadata_field(facet, child)) is not None:
            fields.append(metadata)
        elif child.name == "method":
            fields.append(ProjectedField("method", ProjectedScalar(method)))
    return _object(fields)
