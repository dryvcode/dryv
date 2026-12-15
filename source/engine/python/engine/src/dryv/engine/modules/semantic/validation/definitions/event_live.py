"""Live delivery reaches only subscribers who may see the event."""

from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    NullableTypeExpression,
    ReferenceTypeExpression,
    TypeExpression,
)
from dryv.engine.contracts.semantic.behavior.operations import LiveDelivery
from dryv.engine.modules.semantic.operations import policy_includers
from dryv.engine.modules.semantic.schemas import effective_field, owner_path
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _field_type,
    _registry_name,
    _type_equal,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def validate_live_delivery(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    paths: set[str] = {
        operation.facets.http.path
        for operation in ir.operations.values()
        if operation.facets.http is not None and operation.facets.http.method == "GET"
    }
    for name, event in ir.events.items():
        if event.live is None:
            continue
        path = _child("#/events", name, "live")
        if event.live.path in paths:
            diagnostics.append(
                _error(
                    "ir.event.live_path_taken",
                    f"another route already reads {event.live.path!r}",
                    _child(path, "path"),
                )
            )
        paths.add(event.live.path)
        schema = None if event.payload is None else _registry_name(event.payload.ref, "schemas")
        for problem, segment in _problems(ir, event.live, schema):
            diagnostics.append(_error("ir.event.live_unauthorized", problem, _child(path, segment)))
    return diagnostics


def _problems(ir: DryvIR, live: LiveDelivery, payload: str | None) -> list[tuple[str, str]]:
    """Why a subscriber could receive what they may not see."""

    access = live.access()
    attached = {item.ref for item in access.policy_refs()}
    declared = {ref: ir.policies.get(ref.removeprefix("#/policies/")) for ref in sorted(attached)}
    problems = [
        (f"live policy {ref!r} does not resolve", "policies")
        for ref, policy in declared.items()
        if policy is None
    ]
    if live.across:
        roles = {policy.role for ref in access.required() if (policy := declared[ref]) is not None}
        if "authorization" not in roles:
            problems.append(
                ("every subscriber receives every event: require an authorization policy", "across")
            )
        return problems
    assert live.scope is not None
    bindings = live.scope.bindings
    if payload is None or payload not in ir.schemas:
        return [*problems, ("a scoped live event needs a schema payload", "scope")]
    if sum(binding.any_of is True for binding in bindings) == 1:
        problems.append(("any_of needs at least two bindings", "scope"))
    guaranteed = {ref for ref in access.required() if not policy_includers(ir, ref)}
    for binding in bindings:
        field = effective_field(ir, payload, binding.target.field)
        policy = declared.get(binding.source.policy.ref)
        provided = (
            None
            if policy is None or policy.context is None or policy.context.provides is None
            else policy.context.provides.get(binding.source.name)
        )
        if (
            binding.through
            or binding.target.ref != f"#/schemas/{payload}"
            or field is None
            or field.kind != "property"
            or field.array is not None
        ):
            problems.append(("live scope binds scalar fields of the payload itself", "scope"))
        elif binding.source.policy.ref not in (attached if binding.any_of else guaranteed):
            problems.append(("the scope's policy must be one every subscriber passes", "scope"))
        elif provided is None:
            problems.append((f"the policy does not provide {binding.source.name!r}", "scope"))
        else:
            actual = _field_type(ir, payload, binding.target.field)
            if actual is not None and isinstance(actual.root, NullableTypeExpression):
                # Absence never matches. A present owner must have exactly the policy's type.
                actual = actual.root.value
            expected = TypeExpression(root=ReferenceTypeExpression(ref=provided.ref))
            if actual is None or not _type_equal(actual, expected):
                problems.append(("the provided value and the field differ in type", "scope"))
    owned = owner_path(ir, payload)
    if owned is not None:
        owners = {
            (item.field, item.policy.ref, item.name)
            for item in owned.owners
            if item.policy is not None
        }
        required: set[tuple[str, str, str]] = set()
        alternatives: set[tuple[str, str, str]] = set()
        for item in bindings:
            group = alternatives if item.any_of else required
            group.add((item.target.field, item.source.policy.ref, item.source.name))
        # Every way to pass needs an owner match. An unrelated alternative must not
        # turn a mandatory owner check into an optional one.
        if (
            owned.through
            or not owners
            or not owners <= required | alternatives
            or (not required.intersection(owners) and not alternatives <= owners)
        ):
            problems.append(("the payload is owned: scope it by its declared owner", "scope"))
    return problems
