"""The `rpc` facet of an Operation as a pack reads it."""

from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.operations import rpc_method

from .behavior_base import _object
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
    return _object(
        [ProjectedField("method", ProjectedScalar(method)) for c in children if c.name == "method"]
    )
