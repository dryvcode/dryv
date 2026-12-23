from __future__ import annotations

import re
from collections import Counter

from dryv.engine.contracts.semantic import (
    DryvIR,
    HttpFacet,
    PathInput,
    QueryInput,
    QueryObjectInput,
    StringProperty,
)
from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.contracts.semantic.interfaces.facets import RPC_METHOD_PATTERN
from dryv.engine.modules.semantic.operations import (
    guaranteed_policies,
    holds_sensitive,
    operation_input_fields,
    rpc_method,
)
from dryv.engine.modules.semantic.validation.common import (
    _PATH_PARAMETER,
    _child,
    _effective_group_http_root,
    _effective_scope_http_path,
    _error,
    _reference_kind,
    _registry_name,
    _require,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .connections import validate_connections
from .credentials import validate_credentials
from .files import validate_files
from .response_headers import validate_response_headers
from .streams import validate_streams


def _output_union_members(ir: DryvIR, operation: Operation) -> set[str] | None:
    """The member names of the operation's output when that output is a union."""
    if operation.output is None:
        return None
    name = _registry_name(operation.output.value.ref, "properties/unions")
    union = None if name is None else ir.properties.unions.get(name)
    return None if union is None else set(union.members)


def _validate_http(
    ir: DryvIR,
    operation_name: str,
    facet_name: str,
    facet: HttpFacet,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    operation = ir.operations[operation_name]
    path = _child("#/operations", operation_name, "facets", facet_name)

    group_name = None if operation.group is None else _registry_name(operation.group.ref, "groups")
    group_root = (
        None
        if group_name is None or group_name not in ir.groups
        else _effective_group_http_root(ir, group_name)
    )
    # Validate each public address separately. A repeated segment cannot consume a second
    # value from the same port, and a binding must exist on every provider's path.
    routes = {
        _effective_scope_http_path(ir, app_name, group_name, facet.path) or "/"
        for app_name, app in ir.applications.items()
        if any(ref.ref == f"#/operations/{operation_name}" for ref in app.provides)
    } or {(group_root or "").rstrip("/") + facet.path}
    required_placeholders: set[str] = set()
    placeholders: set[str] | None = None
    for route in sorted(routes):
        counts = Counter(_PATH_PARAMETER.findall(route))
        required_placeholders.update(counts)
        placeholders = set(counts) if placeholders is None else placeholders.intersection(counts)
        for key, count in counts.items():
            if count > 1:
                diagnostics.append(
                    _error(
                        "ir.http.path_placeholder_repeated",
                        f"path placeholder {{{key}}} occurs {count} times in {route!r}; use distinct names",
                        _child(path, "path"),
                    )
                )
    placeholders = placeholders or set()
    bound_placeholders: set[str] = set()
    fields = {item.name: item for item in operation_input_fields(ir, operation)}
    whole_input_bound = False
    seen_inputs: set[str] = set()
    for index, input_binding in enumerate(facet.inputs):
        binding_path = _child(path, "inputs", str(index))
        port = input_binding.port
        target_name = _registry_name(port.ref, "operations")
        whole = port.field is None
        valid = (
            target_name == operation_name
            and port.direction == "input"
            and operation.input is not None
            and (
                (whole and operation.input.schema_ is not None)
                or (not whole and port.field in fields)
            )
        )
        if not valid:
            diagnostics.append(
                _error(
                    "ir.facet.input_port_invalid",
                    "HTTP input binding must target an input field of its owning operation, "
                    "or its whole input when the input is a schema",
                    _child(binding_path, "port"),
                )
            )
            continue
        key = port.field or ""
        if (whole and whole_input_bound) or (not whole and key in seen_inputs):
            diagnostics.append(
                _error(
                    "ir.facet.input_port_duplicate",
                    f"operation input {port.field or '(whole input)'!r} is bound more than once",
                    _child(binding_path, "port"),
                )
            )
            continue
        if whole:
            whole_input_bound = True
        else:
            seen_inputs.add(key)

        source = input_binding.source
        if facet.method in {"GET", "HEAD"} and source.kind in {"body", "multipart", "form"}:
            diagnostics.append(
                _error(
                    "ir.http.body_not_allowed",
                    f"a {facet.method} request has no body; place the input in the path, query, "
                    "header or cookie",
                    _child(binding_path, "source"),
                )
            )
        if source.kind == "precondition":
            item = fields.get(key)
            value = None if item is None else item.value
            primitive = (
                None
                if value is None or value.ref is None
                else ir.properties.primitives.get(
                    value.ref.removeprefix("#/properties/primitives/")
                )
            )
            if (
                whole
                or item is None
                or not isinstance(primitive, StringProperty)
                or not (item.optional or (item.field is not None and item.field.optional is True))
                or (
                    item.field is not None and (item.field.array is not None or item.field.nullable)
                )
            ):
                diagnostics.append(
                    _error(
                        "ir.http.precondition_invalid",
                        "a precondition binds one optional string input field, never the whole input",
                        _child(binding_path, "source"),
                    )
                )
        if (
            isinstance(source, (PathInput, QueryInput, QueryObjectInput))
            and source.exposed is None
            and any(
                item.sensitive or holds_sensitive(ir, item.value)
                for name, item in fields.items()
                if whole or name == key
            )
        ):
            diagnostics.append(
                _error(
                    "ir.http.sensitive_input_exposed",
                    f"sensitive operation input {port.field or '(whole input)'!r} is placed in the "
                    f"{source.kind}; send it elsewhere or mark the binding exposed",
                    _child(binding_path, "source"),
                )
            )
        if port.field is not None:
            for held in guaranteed_policies(ir, operation):
                policy = ir.policies.get(held.removeprefix("#/policies/"))
                if (
                    policy is not None
                    and policy.context
                    and port.field in (policy.context.provides or {})
                ):
                    diagnostics.append(
                        _error(
                            "ir.http.context_shadowed",
                            f"request field {port.field!r} has the name of a value the policy "
                            f"{held!r} provides; rename one of them",
                            _child(binding_path, "port"),
                        )
                    )
        if isinstance(source, PathInput) and source.confirmed_by is not None:
            confirmer = source.confirmed_by.ref
            policy = ir.policies.get(confirmer.removeprefix("#/policies/"))
            requires = {} if policy is None or policy.context is None else policy.context.requires
            if (
                whole
                or confirmer not in guaranteed_policies(ir, operation)
                or port.field not in (requires or {})
            ):
                diagnostics.append(
                    _error(
                        "ir.http.path_confirmation_invalid",
                        "a path value is confirmed by a policy the operation passes and that "
                        "requires the bound input field",
                        _child(binding_path, "source", "confirmed_by"),
                    )
                )
        if source.kind == "path":
            if source.name not in placeholders:
                diagnostics.append(
                    _error(
                        "ir.http.path_binding_unknown",
                        f"path binding {source.name!r} is not declared by the path",
                        _child(binding_path, "source"),
                    )
                )
            else:
                bound_placeholders.add(source.name)
        elif source.kind == "query-object":
            value = operation.input.schema_ if whole and operation.input else fields[key].value
            target = None if value is None else _reference_kind(value.ref)
            if target is None or target[0] not in {"schema", "composite"}:
                diagnostics.append(
                    _error(
                        "ir.http.query_object_type_invalid",
                        "query-object binding requires a schema or composite Operation input",
                        _child(binding_path, "source"),
                    )
                )

    if whole_input_bound and seen_inputs:
        # A whole-input binding (such as a query object) already carries every field of the input, so binding one of its
        # fields again (a path parameter that is also a field of the query schema) is validated twice and the field is
        # then demanded in the query string as well. Bind the fields one by one instead.
        diagnostics.append(
            _error(
                "ir.facet.input_port_overlap",
                f"the whole operation input is bound and so are its fields {sorted(seen_inputs)!r}; bind the fields "
                "individually or bind the whole input only",
                _child(path, "inputs"),
            )
        )

    if not whole_input_bound:
        for name, item in fields.items():
            optional = item.field is not None and item.field.optional is True
            if name not in seen_inputs and not optional:
                diagnostics.append(
                    _error(
                        "ir.http.required_input_unbound",
                        f"operation input field {name!r} is not bound by HTTP",
                        _child(path, "inputs"),
                    )
                )

    for placeholder in sorted(required_placeholders - bound_placeholders):
        diagnostics.append(
            _error(
                "ir.http.path_placeholder_unbound",
                f"path placeholder {placeholder!r} is not bound",
                _child(path, "path"),
            )
        )

    output_bound = False
    answered: set[str] = set()
    statuses: set[int] = set()
    whole_answered = False
    members = _output_union_members(ir, operation)
    for index, output_binding in enumerate(facet.outputs):
        binding_path = _child(path, "outputs", str(index))
        port = output_binding.port
        target_name = _registry_name(port.ref, "operations")
        if target_name != operation_name or port.direction != "output" or operation.output is None:
            diagnostics.append(
                _error(
                    "ir.facet.output_port_invalid",
                    "HTTP output binding must target the output of its owning operation",
                    _child(binding_path, "port"),
                )
            )
            continue
        member = output_binding.member
        if member is not None:
            if members is None or member not in members:
                diagnostics.append(
                    _error(
                        "ir.http.answer_member_invalid",
                        f"answer member {member!r} is not a member of the operation's union output",
                        _child(binding_path, "member"),
                    )
                )
            elif member in answered:
                diagnostics.append(
                    _error(
                        "ir.http.answer_member_duplicate",
                        f"the union member {member!r} is answered more than once",
                        _child(binding_path, "member"),
                    )
                )
            status = output_binding.response.status
            if status in statuses:
                diagnostics.append(
                    _error(
                        "ir.http.answer_status_duplicate",
                        f"HTTP status {status} cannot distinguish these union members",
                        _child(binding_path, "response", "status"),
                    )
                )
            statuses.add(status)
            answered.add(member)
            if whole_answered:
                diagnostics.append(
                    _error(
                        "ir.http.answer_member_mixed",
                        "an output is answered once as a whole or once per union member, not both",
                        _child(binding_path, "member"),
                    )
                )
            output_bound = True
            diagnostics.extend(
                validate_response_headers(ir, operation, output_binding, binding_path)
            )
            continue
        if answered:
            diagnostics.append(
                _error(
                    "ir.http.answer_member_mixed",
                    "an output is answered once as a whole or once per union member, not both",
                    _child(binding_path, "port"),
                )
            )
            continue
        if output_bound:
            diagnostics.append(
                _error(
                    "ir.facet.output_port_duplicate",
                    "the operation output is mapped more than once",
                    _child(binding_path, "port"),
                )
            )
            continue
        output_bound = True
        whole_answered = True
        diagnostics.extend(validate_response_headers(ir, operation, output_binding, binding_path))
    if answered and members is not None and answered != members:
        diagnostics.append(
            _error(
                "ir.http.answer_member_missing",
                f"union members {sorted(members - answered)!r} have no answer",
                _child(path, "outputs"),
            )
        )

    diagnostics.extend(validate_credentials(ir, operation, facet, path))

    declared_failures = {reference.ref for reference in operation.failures}
    seen_failures: set[str] = set()
    for index, mapping in enumerate(facet.failures):
        failure_path = _child(path, "failures", str(index))
        diagnostics.extend(
            _require(
                mapping.failure,
                ir.failures,
                registry_name="failures",
                kind="failure",
                code="ir.failure.unresolved_reference",
                path=_child(failure_path, "failure"),
            )
        )
        if mapping.failure.ref not in declared_failures:
            diagnostics.append(
                _error(
                    "ir.http.failure_not_declared",
                    f"failure {mapping.failure.ref!r} is not declared by the operation",
                    _child(failure_path, "failure"),
                )
            )
        if mapping.failure.ref in seen_failures:
            diagnostics.append(
                _error(
                    "ir.http.failure_duplicate",
                    f"failure {mapping.failure.ref!r} is mapped more than once",
                    failure_path,
                )
            )
        seen_failures.add(mapping.failure.ref)
    return diagnostics


_RPC_METHOD = re.compile(RPC_METHOD_PATTERN)


def _validate_rpc(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    owners: dict[str, str] = {}
    failure_codes: dict[str, str] = {}
    checked: set[str] = set()
    for operation_name, operation in ir.operations.items():
        method = rpc_method(operation_name, operation)
        if method is None:
            continue
        path = _child("#/operations", operation_name, "facets", "rpc")
        if operation.feature is None:
            diagnostics.append(
                _error(
                    "ir.rpc.feature_required",
                    f"operation {operation_name!r} has an rpc facet but no owning feature; "
                    "rpc operations must belong to a feature",
                    f"operations.{operation_name}.feature",
                )
            )
        if _RPC_METHOD.fullmatch(method) is None or method.startswith("rpc."):
            diagnostics.append(
                _error(
                    "ir.rpc.method_invalid",
                    f"rpc method {method!r} must be dot-separated names of letters, digits, '_' and '-', "
                    "and must not start with 'rpc.' (reserved by JSON-RPC)",
                    _child(path, "method"),
                )
            )
        # The wire identifies a failure by code alone. Several methods may share
        # the same failure, but decoding cannot select between two definitions.
        for reference in operation.failures:
            name = _registry_name(reference.ref, "failures")
            if name is None or name in checked or name not in ir.failures:
                continue
            checked.add(name)
            code = ir.failures[name].code
            owner = failure_codes.setdefault(code, name)
            if owner != name:
                diagnostics.append(
                    _error(
                        "ir.rpc.failure_code_duplicate",
                        f"rpc failure code {code!r} is already used by failure {owner!r}",
                        _child("#/failures", name, "code"),
                    )
                )
        first = owners.setdefault(method, operation_name)
        if first != operation_name:
            diagnostics.append(
                _error(
                    "ir.rpc.method_duplicate",
                    f"rpc method {method!r} is already used by operation {first!r}",
                    _child(path, "method"),
                )
            )
    return diagnostics


def _validate_facets(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = [
        *_validate_rpc(ir),
        *validate_files(ir),
        *validate_streams(ir),
        *validate_connections(ir),
    ]
    for operation_name, operation in ir.operations.items():
        if operation.facets.http is not None:
            if operation.feature is None:
                diagnostics.append(
                    _error(
                        "ir.http.feature_required",
                        f"operation {operation_name!r} has an HTTP facet but no owning feature; "
                        "HTTP operations must belong to a feature",
                        f"operations.{operation_name}.feature",
                    )
                )
            diagnostics.extend(_validate_http(ir, operation_name, "http", operation.facets.http))
    return diagnostics
