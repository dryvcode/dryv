"""Only stable, required scalar inputs and trusted identities can scope replays."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation, OperationPortRef
from dryv.engine.contracts.semantic.behavior.operations import PolicyProvidedValueRef, Retry
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.semantic.operations import (
    guaranteed_policies,
    operation_input_field,
    operation_port_value,
)
from dryv.engine.modules.semantic.schemas import effective_field
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .cache import validate_cache


def _total_delay(first: float, retry: Retry) -> float:
    """The delays between all attempts, added up, with growth and ceiling applied."""
    total = 0.0
    delay = float(first)
    for _ in range(retry.max_attempts - 1):
        total += delay
        if retry.growth == "exponential":
            delay *= 2
        if retry.ceiling is not None:
            delay = min(delay, float(retry.ceiling.seconds))
    return total


def _scalar(ir: DryvIR, ref: str | None) -> bool:
    if not ref:
        return False
    for kind, registry in (
        ("primitives", ir.properties.primitives),
        ("enums", ir.properties.enums),
        ("temporal", ir.properties.temporal),
    ):
        prefix = f"#/properties/{kind}/"
        if ref.startswith(prefix) and ref[len(prefix) :] in registry:
            return True
    return False


def required_scalar_input(
    ir: DryvIR, operation: Operation, name: str, key: OperationPortRef
) -> bool:
    """Every segment must be singular and present, including a nested field's parents."""
    if key.ref != f"#/operations/{name}" or key.direction != "input":
        return False
    if key.field is None:
        if operation.input is None or operation.input.schema_ is None:
            return False
        ref: str | None = operation.input.schema_.ref
    else:
        root = operation_input_field(ir, operation, key.field)
        if root is None or root.optional or root.value is None:
            return False
        if root.field is not None and (root.field.nullable or root.field.array is not None):
            return False
        ref = root.value.ref
    for segment in key.path or ():
        if not ref or not ref.startswith("#/schemas/"):
            return False
        nested = effective_field(ir, ref.removeprefix("#/schemas/"), segment)
        if nested is None or nested.optional or nested.nullable or nested.array is not None:
            return False
        ref = nested.ref
    return _scalar(ir, ref)


def trusted_scalar(ir: DryvIR, operation: Operation, source: PolicyProvidedValueRef) -> bool:
    if source.policy.ref not in guaranteed_policies(ir, operation):
        return False
    policy = ir.policies.get(source.policy.ref.removeprefix("#/policies/"))
    if policy is None or policy.context is None:
        return False
    value = (policy.context.provides or {}).get(source.name)
    return value is not None and _scalar(ir, value.ref)


def _safe_read(ir: DryvIR, operation: Operation) -> bool:
    effects = operation.effects
    if (
        operation.mutation is not None
        or operation.emits
        or operation.emissions
        or operation.execution.invalidates
        or (effects is not None and (effects.external or effects.writes))
        or operation.role in {"create", "update", "delete"}
    ):
        return False
    if operation.query is None:
        return operation.role in {"detail", "list", "search", "validate"}
    query = ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
    return isinstance(query, Query) or (isinstance(query, TransactionQuery) and query.read_only)


def validate_execution(
    ir: DryvIR, operation: Operation, name: str, path: str
) -> list[RuntimeIRDiagnostic]:
    diagnostics = validate_cache(ir, operation, path, read_only=_safe_read(ir, operation))
    seen: set[tuple[object, ...]] = set()
    for index, limit in enumerate(operation.execution.rate_limits):
        key = limit.key
        location = _child(path, "execution", "rate_limits", str(index))
        if isinstance(key, OperationPortRef) and not required_scalar_input(
            ir, operation, name, key
        ):
            diagnostics.append(
                _error(
                    "ir.execution.rate_key_invalid",
                    "a rate key must be a required non-null scalar input of this operation",
                    _child(location, "key"),
                )
            )
        identity = (key.model_dump_json(by_alias=True), limit.window.seconds)
        if identity in seen:
            diagnostics.append(
                _error(
                    "ir.execution.rate_limit_duplicate",
                    "declare one limit for a given key and window",
                    location,
                )
            )
        seen.add(identity)
    if operation.execution.job is not None:
        location = _child(path, "execution", "job")
        if operation.execution.mode != "async":
            diagnostics.append(
                _error("ir.job.mode_invalid", "a background job runs asynchronously", location)
            )
        # A schedule supplies a trusted system submitter, never a public caller identity.
        facets = operation.facets
        schedule_only = facets.schedule is not None and not (
            facets.http or facets.rpc or facets.websocket
        )
        if not schedule_only and not operation.access.authenticated:
            diagnostics.append(
                _error(
                    "ir.job.submitter_required",
                    "a job requires an authenticated submitter or a system schedule",
                    location,
                )
            )
        if operation.execution.cache is not None:
            diagnostics.append(
                _error(
                    "ir.job.cache_invalid",
                    "never share a submitter's job handle through a cache",
                    location,
                )
            )
        if facets.http is not None and any(
            binding.response.status != 202 for binding in facets.http.outputs
        ):
            diagnostics.append(
                _error(
                    "ir.job.status_invalid",
                    "a background submission returns accepted (202), not the eventual result",
                    location,
                )
            )
    approved: set[tuple[str, ...]] = set()
    for position, port in enumerate(operation.execution.approval or ()):
        location = _child(path, "execution", "approval", str(position))
        field = operation_input_field(ir, operation, port.field or "")
        segments = ((port.field,) if port.field is not None else ()) + tuple(port.path or ())
        if (
            port.ref != f"#/operations/{name}"
            or port.direction != "input"
            or (field is not None and field.stream)
            or operation_port_value(ir, operation, port) is None
        ):
            diagnostics.append(
                _error(
                    "ir.execution.approval_input_invalid",
                    "approval must name an input of this operation whose value is available before execution",
                    location,
                )
            )
        elif segments in approved:
            diagnostics.append(
                _error(
                    "ir.execution.approval_input_duplicate",
                    "approval lists this input twice",
                    location,
                )
            )
        approved.add(segments)
    replay = operation.execution.idempotency
    retry = operation.execution.retry
    if retry is not None:
        retry_path = _child(path, "execution", "retry")
        if retry.backoff is None and (retry.growth is not None or retry.ceiling is not None):
            diagnostics.append(
                _error(
                    "ir.execution.retry_backoff_required",
                    "growth and ceiling shape the delay, so they need a backoff",
                    retry_path,
                )
            )
        if retry.growth == "exponential" and retry.max_attempts < 3:
            diagnostics.append(
                _error(
                    "ir.execution.retry_growth_invalid",
                    "exponential growth shows only from the third attempt",
                    _child(retry_path, "growth"),
                )
            )
        if (
            retry.ceiling is not None
            and retry.backoff is not None
            and retry.ceiling.seconds < retry.backoff.seconds
        ):
            diagnostics.append(
                _error(
                    "ir.execution.retry_ceiling_invalid",
                    "the ceiling cannot be shorter than the first delay",
                    _child(retry_path, "ceiling"),
                )
            )
        if retry.deadline is not None and operation.execution.timeout is None:
            diagnostics.append(
                _error(
                    "ir.execution.retry_deadline_invalid",
                    "a deadline scope needs the timeout it applies to",
                    _child(retry_path, "deadline"),
                )
            )
    if operation.execution.expiry is not None and not operation.execution.approval:
        diagnostics.append(
            _error(
                "ir.execution.approval_expiry_invalid",
                "an expiry belongs to an approval",
                _child(path, "execution", "expiry"),
            )
        )
    if retry is not None and retry.max_attempts > 1 and not _safe_read(ir, operation):
        if replay is None:
            diagnostics.append(
                _error(
                    "ir.execution.retry_unsafe",
                    "multiple attempts require a read without effects or replay protection",
                    _child(path, "execution", "retry"),
                )
            )
        elif (
            retry.backoff is not None
            and _total_delay(retry.backoff.seconds, retry) >= replay.retention.seconds
        ):
            diagnostics.append(
                _error(
                    "ir.execution.retry_exceeds_retention",
                    "the retry delays alone reach the end of the replay window",
                    _child(path, "execution", "retry"),
                )
            )
    if replay is not None:
        target = _child(path, "execution", "idempotency")
        if replay.key != "client" and not required_scalar_input(ir, operation, name, replay.key):
            diagnostics.append(
                _error(
                    "ir.execution.idempotency_key_invalid",
                    "use a required non-null scalar input of this operation or a client key",
                    _child(target, "key"),
                )
            )
        if replay.boundary != "caller" and not trusted_scalar(ir, operation, replay.boundary):
            diagnostics.append(
                _error(
                    "ir.execution.idempotency_boundary_invalid",
                    "a tenant boundary needs a scalar provided by a guaranteed policy",
                    _child(target, "boundary"),
                )
            )
    return diagnostics
