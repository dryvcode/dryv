"""Checks for the credentials a route accepts, issues and clears."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, HttpFacet, StringProperty
from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import _child, _error, _registry_name
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def validate_credentials(
    ir: DryvIR, operation: Operation, facet: HttpFacet, path: str
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    proofs = [(item.kind, item.name) for item in facet.auth]
    if len(set(proofs)) != len(proofs):
        diagnostics.append(
            _error(
                "ir.http.credential_duplicate",
                "a route accepts each credential once",
                _child(path, "auth"),
            )
        )
    if any(item.kind != "cookie" for item in facet.clear):
        diagnostics.append(
            _error(
                "ir.http.credential_not_cookie",
                "only a cookie can be cleared",
                _child(path, "clear"),
            )
        )
    issue = facet.issue
    if issue is None:
        return diagnostics
    if issue.cookie.kind != "cookie":
        diagnostics.append(
            _error(
                "ir.http.credential_not_cookie",
                "only a cookie can be issued",
                _child(path, "issue", "cookie"),
            )
        )
    schema = (
        None
        if operation.output is None or operation.output.array is not None
        else _registry_name(operation.output.value.ref, "schemas")
    )
    field = None if schema is None else dict(effective_fields(ir, schema)).get(issue.field)
    primitive = (
        None
        if field is None or field.ref is None
        else ir.properties.primitives.get(field.ref.removeprefix("#/properties/primitives/"))
    )
    if (
        field is None
        or not field.optional
        or field.array is not None
        or not isinstance(primitive, StringProperty)
        or not facet.outputs
        or any(
            header.field == issue.field
            for binding in facet.outputs
            for header in binding.response.headers
        )
    ):
        diagnostics.append(
            _error(
                "ir.http.credential_issue_invalid",
                f"issued value {issue.field!r} must be an optional string field of one output "
                "schema, with the output bound and the field in no response header",
                _child(path, "issue", "field"),
            )
        )
    return diagnostics
