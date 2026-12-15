"""A cached operation is a finite read. Public sharing requires an unrestricted read."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _private_values(ir: DryvIR, operation: Operation) -> bool:
    inputs = operation_input_fields(ir, operation)
    if any(item.sensitive for item in inputs):
        return True
    pending = [item.value.ref for item in inputs if item.value is not None]
    if operation.output is not None:
        pending.append(operation.output.value.ref)
    visited: set[str] = set()
    while pending:
        ref = pending.pop()
        if ref in visited or not ref.startswith("#/schemas/"):
            continue
        visited.add(ref)
        name = ref.removeprefix("#/schemas/")
        for _, field in effective_fields(ir, name):
            if field.sensitive or (field.policy is not None and field.policy.read):
                return True
            if field.ref:
                pending.append(field.ref)
    return False


def validate_cache(
    ir: DryvIR, operation: Operation, path: str, *, read_only: bool
) -> list[RuntimeIRDiagnostic]:
    errors: list[RuntimeIRDiagnostic] = []
    execution = operation.execution
    cache = execution.cache
    if cache is not None:
        location = _child(path, "execution", "cache")
        if (
            not read_only
            or execution.mode != "sync"
            or execution.approval
            or execution.idempotency
            or operation.output is None
            or operation.output.stream
            or any(item.stream for item in operation_input_fields(ir, operation))
        ):
            errors.append(
                _error(
                    "ir.cache.read_required",
                    "only a synchronous, finite read without approval or replay may be cached",
                    location,
                )
            )
        if cache.shared and (
            operation.access.authenticated
            or operation.access.policies
            or operation.scope
            or operation.across
            or _private_values(ir, operation)
        ):
            errors.append(
                _error(
                    "ir.cache.sharing_forbidden",
                    "a shared cache requires a public read without scoped or sensitive values",
                    location,
                )
            )
    seen: set[str] = set()
    for index, target in enumerate(execution.invalidates):
        read = ir.operations.get(target.ref.removeprefix("#/operations/"))
        if target.ref in seen or (
            read is not None and (read is operation or read.execution.cache is None)
        ):
            errors.append(
                _error(
                    "ir.cache.invalidation_invalid",
                    "invalidate each other cached read at most once",
                    _child(path, "execution", "invalidates", str(index)),
                )
            )
        seen.add(target.ref)
    return errors
