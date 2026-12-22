"""Schedules and WebSocket connections: who runs, what overlaps, and where inputs come from."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.contracts.semantic.interfaces.facets import (
    DailySchedule,
    ScheduleFacet,
    WebSocketFacet,
    WebSocketPathInput,
)
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.validation.common import _PATH_PARAMETER, _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _authorized(ir: DryvIR, operation: Operation) -> bool:
    for item in operation.access.policy_refs():
        policy = ir.policies.get(item.ref.removeprefix("#/policies/"))
        if policy is not None and policy.role == "authorization":
            return True
    return False


def _validate_schedule(
    ir: DryvIR, name: str, operation: Operation, facet: ScheduleFacet
) -> list[RuntimeIRDiagnostic]:
    path = _child("#/operations", name, "facets", "schedule")
    diagnostics: list[RuntimeIRDiagnostic] = []
    if facet.overlap == "allow" and operation.execution.idempotency is None:
        diagnostics.append(
            _error(
                "ir.schedule.overlap_unsafe",
                "overlapping runs need replay protection so the work is idempotent",
                _child(path, "overlap"),
            )
        )
    if not isinstance(facet.schedule, DailySchedule):
        for field in ("skipped", "repeated"):
            if getattr(facet.schedule, field, None) is not None:
                diagnostics.append(
                    _error(
                        "ir.schedule.local_time_invalid",
                        f"{field} applies only to a daily schedule",
                        _child(path, "schedule", field),
                    )
                )
    return diagnostics


def _validate_websocket(
    ir: DryvIR, name: str, operation: Operation, facet: WebSocketFacet
) -> list[RuntimeIRDiagnostic]:
    path = _child("#/operations", name, "facets", "websocket")
    diagnostics: list[RuntimeIRDiagnostic] = []
    fields = {item.name: item for item in operation_input_fields(ir, operation)}
    placeholders = set(_PATH_PARAMETER.findall(facet.path))
    bound: set[str] = set()
    named: set[str] = set()
    for index, binding in enumerate(facet.inputs):
        location = _child(path, "inputs", str(index))
        port = binding.port
        field = None if port.field is None else fields.get(port.field)
        if (
            port.ref != f"#/operations/{name}"
            or port.direction != "input"
            or field is None
            or field.stream
        ):
            diagnostics.append(
                _error(
                    "ir.websocket.input_port_invalid",
                    "a WebSocket binding places one non-streamed input field of its operation",
                    _child(location, "port"),
                )
            )
            continue
        if port.field in bound:
            diagnostics.append(
                _error(
                    "ir.websocket.input_port_duplicate",
                    f"input {port.field!r} is bound more than once",
                    _child(location, "port"),
                )
            )
        bound.add(port.field or "")
        if isinstance(binding.source, WebSocketPathInput):
            if binding.source.name not in placeholders:
                diagnostics.append(
                    _error(
                        "ir.websocket.path_input_unknown",
                        f"the path has no {{{binding.source.name}}} placeholder",
                        _child(location, "source"),
                    )
                )
            named.add(binding.source.name)
    if facet.inputs or placeholders:
        for placeholder in sorted(placeholders - named):
            diagnostics.append(
                _error(
                    "ir.websocket.path_placeholder_unbound",
                    f"path placeholder {{{placeholder}}} is not bound to an input",
                    _child(path, "path"),
                )
            )
        for field_name, item in fields.items():
            if not item.stream and not item.optional and field_name not in bound:
                diagnostics.append(
                    _error(
                        "ir.websocket.required_input_unbound",
                        f"required input {field_name!r} has no path or opening-message source",
                        _child(path, "inputs"),
                    )
                )
    return diagnostics


def validate_connections(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, operation in ir.operations.items():
        if operation.facets.schedule is not None:
            diagnostics.extend(_validate_schedule(ir, name, operation, operation.facets.schedule))
        if operation.facets.websocket is not None:
            diagnostics.extend(_validate_websocket(ir, name, operation, operation.facets.websocket))
    return diagnostics
