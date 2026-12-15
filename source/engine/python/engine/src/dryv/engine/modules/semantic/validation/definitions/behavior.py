from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from dryv.engine.contracts.semantic import (
    DryvIR,
    EventOperationListener,
    EventWorkflowListener,
    OperationRole,
    ProjectionPurpose,
    SchemaRef,
)
from dryv.engine.modules.semantic.operations import (
    operation_input_field,
    operation_port_value,
    workflow_step_inputs,
)
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _registry_name,
    _require,
    _validate_group_reference,
    _validate_type,
    _validate_value_ref,
    _value_ref_equal,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .operation_scope import validate_operation_scope
from .ownership import (
    validate_owner_declarations,
    validate_ownership,
)


@dataclass(frozen=True, slots=True)
class _ProjectionCompatibility:
    input: frozenset[ProjectionPurpose] | None = None
    output: frozenset[ProjectionPurpose] | None = None


_READ: frozenset[ProjectionPurpose] = frozenset[ProjectionPurpose]({"read", "custom"})
_QUERY: frozenset[ProjectionPurpose] = frozenset[ProjectionPurpose]({"query", "custom"})
_PROJECTION_COMPATIBILITY: dict[OperationRole, _ProjectionCompatibility] = {
    "create": _ProjectionCompatibility(
        input=frozenset[ProjectionPurpose]({"create", "custom"}),
        output=_READ,
    ),
    "update": _ProjectionCompatibility(
        input=frozenset[ProjectionPurpose]({"edit", "custom"}),
        output=_READ,
    ),
    "delete": _ProjectionCompatibility(input=_QUERY, output=_READ),
    "detail": _ProjectionCompatibility(input=_QUERY, output=_READ),
    "list": _ProjectionCompatibility(input=_QUERY, output=_READ),
    "search": _ProjectionCompatibility(input=_QUERY, output=_READ),
}


def _validate_operation_projection(
    ir: DryvIR,
    *,
    role: OperationRole,
    direction: Literal["input", "output"],
    value: object,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    if not isinstance(value, SchemaRef):
        return []
    schema_name = _registry_name(value.ref, "schemas")
    schema = None if schema_name is None else ir.schemas.get(schema_name)
    if schema is None or schema.projection is None:
        return []
    rule = _PROJECTION_COMPATIBILITY.get(role)
    allowed = None if rule is None else (rule.input if direction == "input" else rule.output)
    if allowed is None or schema.projection.purpose in allowed:
        return []
    expected = ", ".join(sorted(allowed))
    return [
        _error(
            "ir.operation.projection_purpose_incompatible",
            f"operation role {role} requires {direction} projection purpose {expected}; "
            f"{value.ref!r} has purpose {schema.projection.purpose}",
            path,
        )
    ]


def _validate_listener_inputs(
    ir: DryvIR,
    *,
    event_name: str,
    listener_path: str,
    listener_inputs: Sequence[object],
) -> list[RuntimeIRDiagnostic]:
    event = ir.events[event_name]
    payload = event.payload
    if payload is None:
        if listener_inputs:
            return [
                _error(
                    "ir.event.listener_input_incompatible",
                    "an Event without a payload cannot directly satisfy listener inputs",
                    listener_path,
                )
            ]
        return []
    if len(listener_inputs) != 1:
        return [
            _error(
                "ir.event.listener_input_incompatible",
                "an Event payload listener must expose exactly one direct input",
                listener_path,
            )
        ]
    listener_port = listener_inputs[0]
    listener_value = getattr(listener_port, "value", None)
    if listener_value is None or not _value_ref_equal(payload, listener_value):
        return [
            _error(
                "ir.event.listener_input_incompatible",
                "Event payload does not match the listener input value",
                listener_path,
            )
        ]
    return []


def _validate_behavior(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, policy in ir.policies.items():
        diagnostics.extend(
            _validate_group_reference(ir, policy.group, _child("#/policies", name, "group"))
        )

    for name, failure in ir.failures.items():
        path = _child("#/failures", name)
        diagnostics.extend(_validate_group_reference(ir, failure.group, _child(path, "group")))
        if failure.payload is not None:
            diagnostics.extend(_validate_type(ir, failure.payload, _child(path, "payload")))

    for name, event in ir.events.items():
        path = _child("#/events", name)
        diagnostics.extend(_validate_group_reference(ir, event.group, _child(path, "group")))
        if event.payload is not None:
            diagnostics.extend(_validate_value_ref(ir, event.payload, _child(path, "payload")))
        for index, listener in enumerate(event.listeners):
            listener_path = _child(path, "listeners", str(index))
            if isinstance(listener, EventOperationListener):
                operation_name = _registry_name(listener.operation.ref, "operations")
                operation = None if operation_name is None else ir.operations.get(operation_name)
                if operation is None:
                    diagnostics.append(
                        _error(
                            "ir.operation.unresolved_reference",
                            f"listener operation {listener.operation.ref!r} does not resolve",
                            _child(listener_path, "operation"),
                        )
                    )
                else:
                    diagnostics.extend(
                        _validate_listener_inputs(
                            ir,
                            event_name=name,
                            listener_path=listener_path,
                            listener_inputs=workflow_step_inputs(operation),
                        )
                    )
            elif isinstance(listener, EventWorkflowListener):
                workflow_name = _registry_name(listener.workflow.ref, "workflows")
                workflow = None if workflow_name is None else ir.workflows.get(workflow_name)
                if workflow is None:
                    diagnostics.append(
                        _error(
                            "ir.workflow.unresolved_reference",
                            f"listener workflow {listener.workflow.ref!r} does not resolve",
                            _child(listener_path, "workflow"),
                        )
                    )
                else:
                    diagnostics.extend(
                        _validate_listener_inputs(
                            ir,
                            event_name=name,
                            listener_path=listener_path,
                            listener_inputs=workflow.inputs,
                        )
                    )

    diagnostics.extend(validate_owner_declarations(ir))
    for name, operation in ir.operations.items():
        path = _child("#/operations", name)
        diagnostics.extend(_validate_group_reference(ir, operation.group, _child(path, "group")))
        diagnostics.extend(validate_operation_scope(ir, operation, path))
        diagnostics.extend(validate_ownership(ir, operation, path))
        named: set[str] = set()
        for index, item in enumerate(operation.failure_fields or []):
            if (
                item.failure not in operation.failures
                or item.failure.ref in named
                or item.input.ref != f"#/operations/{name}"
                or item.input.direction != "input"
                or operation_port_value(ir, operation, item.input) is None
            ):
                diagnostics.append(
                    _error(
                        "ir.operation.failure_field_invalid",
                        "a failure field names one declared failure and an input of its operation",
                        _child(path, "failure_fields", str(index)),
                    )
                )
            named.add(item.failure.ref)
        if operation.input is not None:
            if operation.input.schema_ is not None:
                diagnostics.extend(
                    _validate_value_ref(
                        ir, operation.input.schema_, _child(path, "input", "schema")
                    )
                )
                if operation.role is not None:
                    diagnostics.extend(
                        _validate_operation_projection(
                            ir,
                            role=operation.role,
                            direction="input",
                            value=operation.input.schema_,
                            path=_child(path, "input", "schema"),
                        )
                    )
            for index, port in enumerate(operation.input.fields or []):
                diagnostics.extend(
                    _validate_value_ref(
                        ir, port.value, _child(path, "input", "fields", str(index), "value")
                    )
                )
                if operation.role is not None:
                    diagnostics.extend(
                        _validate_operation_projection(
                            ir,
                            role=operation.role,
                            direction="input",
                            value=port.value,
                            path=_child(path, "input", "fields", str(index), "value"),
                        )
                    )
        if operation.output is not None:
            diagnostics.extend(
                _validate_value_ref(ir, operation.output.value, _child(path, "output", "value"))
            )
            if operation.role is not None:
                diagnostics.extend(
                    _validate_operation_projection(
                        ir,
                        role=operation.role,
                        direction="output",
                        value=operation.output.value,
                        path=_child(path, "output", "value"),
                    )
                )
        for index, failure_ref in enumerate(operation.failures):
            diagnostics.extend(
                _require(
                    failure_ref,
                    ir.failures,
                    registry_name="failures",
                    kind="failure",
                    code="ir.failure.unresolved_reference",
                    path=_child(path, "failures", str(index)),
                )
            )
        for index, event_ref in enumerate(operation.emits):
            diagnostics.extend(
                _require(
                    event_ref,
                    ir.events,
                    registry_name="events",
                    kind="event",
                    code="ir.event.unresolved_reference",
                    path=_child(path, "emits", str(index)),
                )
            )
        for index, policy_ref in enumerate(operation.access.policy_refs()):
            diagnostics.extend(
                _require(
                    policy_ref,
                    ir.policies,
                    registry_name="policies",
                    kind="policy",
                    code="ir.policy.unresolved_reference",
                    path=_child(path, "access", "policies", str(index)),
                )
            )
        for index, invalidated in enumerate(operation.execution.invalidates):
            diagnostics.extend(
                _require(
                    invalidated,
                    ir.operations,
                    registry_name="operations",
                    kind="operation",
                    code="ir.operation.unresolved_reference",
                    path=_child(path, "execution", "invalidates", str(index)),
                )
            )
        if operation.execution.idempotency is not None:
            key = operation.execution.idempotency.key
            operation_name = _registry_name(key.ref, "operations")
            if (
                operation_name != name
                or key.direction != "input"
                or operation_input_field(ir, operation, key.field or "") is None
            ):
                diagnostics.append(
                    _error(
                        "ir.execution.idempotency_key_invalid",
                        "idempotency key must reference an input field of the same operation",
                        _child(path, "execution", "idempotency", "key"),
                    )
                )
    return diagnostics
