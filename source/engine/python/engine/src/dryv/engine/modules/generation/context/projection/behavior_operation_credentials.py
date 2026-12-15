"""Projects the credentials of an HTTP facet."""

from __future__ import annotations

from dryv.engine.contracts.semantic.interfaces.facets import HttpCredential, HttpCredentialIssue
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .behavior_base import _object, _optional
from .models import ProjectedField, ProjectedNull, ProjectedScalar, ProjectedValue
from .requests import RequestedField, requested_children


def project_credential(source: HttpCredential, request: RequestedField) -> ProjectedValue:
    values = {
        "kind": ProjectedScalar(source.kind),
        "name": _optional(source.name),
        "max_age": _optional(source.max_age),
        "same_site": _optional(source.same_site),
    }
    return _object(
        [
            ProjectedField(child.name, values[child.name])
            for child in requested_children(request, ContextTypeRef("http-credential"))
        ]
    )


def project_issue(source: HttpCredentialIssue | None, request: RequestedField) -> ProjectedValue:
    if source is None:
        return ProjectedNull()
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("http-credential-issue")):
        if child.name == "cookie":
            fields.append(ProjectedField("cookie", project_credential(source.cookie, child)))
        else:
            fields.append(ProjectedField("field", ProjectedScalar(source.field)))
    return _object(fields)
