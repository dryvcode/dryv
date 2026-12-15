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
    names: set[str] = set()
    for action, cookies in (
        ("clear", facet.clear),
        ("issue", [item.cookie for item in facet.issue]),
    ):
        for index, cookie in enumerate(cookies):
            target = _child(path, action, str(index))
            if cookie.kind != "cookie" or cookie.name is None:
                diagnostics.append(
                    _error("ir.http.credential_not_cookie", f"{action} requires a cookie", target)
                )
            elif cookie.name in names:
                diagnostics.append(
                    _error(
                        "ir.http.credential_duplicate",
                        f"cookie {cookie.name!r} can be issued or cleared only once per response",
                        target,
                    )
                )
            else:
                names.add(cookie.name)
    if not facet.issue:
        return diagnostics
    schema = (
        None
        if operation.output is None or operation.output.array is not None
        else _registry_name(operation.output.value.ref, "schemas")
    )
    fields = {} if schema is None else dict(effective_fields(ir, schema))
    exposed = {header.field for binding in facet.outputs for header in binding.response.headers}
    issued: set[str] = set()
    for index, issue in enumerate(facet.issue):
        target = _child(path, "issue", str(index), "field")
        if issue.field in issued:
            diagnostics.append(
                _error(
                    "ir.http.credential_duplicate",
                    f"output field {issue.field!r} may supply only one cookie",
                    target,
                )
            )
        issued.add(issue.field)
        field = fields.get(issue.field)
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
            or issue.field in exposed
        ):
            diagnostics.append(
                _error(
                    "ir.http.credential_issue_invalid",
                    f"issued value {issue.field!r} must be an optional string field of one output "
                    "schema, with the output bound and the field in no response header",
                    target,
                )
            )
    return diagnostics
