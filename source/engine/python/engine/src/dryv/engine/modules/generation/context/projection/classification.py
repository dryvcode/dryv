from __future__ import annotations

from dryv.engine.modules.generation.context.models import ContextTypeRef

from .models import ProjectedField, ProjectedObject, ProjectedScalar
from .requests import RequestedField, requested_children
from .semantic_base import _object


def project_flags(
    request: RequestedField,
    context_type: str,
    active: frozenset[str],
) -> ProjectedObject:
    return _object(
        [
            ProjectedField(child.name, ProjectedScalar(child.name in active))
            for child in requested_children(request, ContextTypeRef(context_type))
        ]
    )
