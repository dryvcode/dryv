"""The response headers of an HTTP output as a pack reads them."""

from __future__ import annotations

from dryv.engine.contracts.semantic.interfaces.facets import HttpOutputBinding
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .behavior_base import _object, _optional
from .models import ProjectedCollection, ProjectedField, ProjectedNull
from .naming import NameProjector
from .requests import RequestedField, requested_children


def project_response_headers(
    binding: HttpOutputBinding, request: RequestedField, names: NameProjector
) -> ProjectedCollection:
    children = requested_children(request, ContextTypeRef("http-response-header"))
    return ProjectedCollection(
        tuple(
            _object(
                [
                    ProjectedField(
                        child.name,
                        (names.project(header.field, child) if header.field else ProjectedNull())
                        if child.name == "field_name"
                        else _optional(getattr(header, child.name)),
                    )
                    for child in children
                ]
            )
            for header in binding.response.headers
        )
    )
