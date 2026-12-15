"""Warn about security meanings that a pack's output would silently ignore."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.packs.document import SecurityRule
from dryv.engine.contracts.semantic import Operation, Policy
from dryv.engine.modules.generation.planning.selection import SemanticIndexes

Policies = dict[str, Policy]


def _included(policies: Policies) -> set[str]:
    return {item.ref for policy in policies.values() for item in policy.includes or []}


def _evaluated(operation: Operation, policies: Policies) -> Iterator[Policy]:
    """The operation's policies and, because passing one passes these, whatever includes them."""

    pending = [item.ref for item in operation.access.policy_refs()]
    seen: set[str] = set()
    while pending:
        reference = pending.pop()
        if reference in seen or reference not in policies:
            continue
        seen.add(reference)
        yield policies[reference]
        pending.extend(
            includer
            for includer, policy in policies.items()
            if any(item.ref == reference for item in policy.includes or [])
        )


# A new security meaning is one name in SecurityRule and one line here.
SECURITY_RULES: dict[SecurityRule, Callable[[Operation, Policies], bool]] = {
    "authentication": lambda operation, _: operation.access.authenticated,
    "policies": lambda operation, _: bool(operation.access.policies),
    "policy-decisions": lambda operation, policies: any(
        policy.decides is not None for policy in _evaluated(operation, policies)
    ),
    "policy-groups": lambda operation, _: any(
        len(group) > 1 for group in operation.access.requirements()
    ),
    "policy-inclusion": lambda operation, policies: any(
        item.ref in _included(policies) for item in operation.access.policy_refs()
    ),
    "record-scope": lambda operation, _: operation.scope is not None,
    "record-scope-alternatives": lambda operation, _: (
        operation.scope is not None and any(binding.any_of for binding in operation.scope.bindings)
    ),
    "record-scope-relation": lambda operation, _: (
        operation.scope is not None and any(binding.through for binding in operation.scope.bindings)
    ),
    "rate-limit": lambda operation, _: bool(operation.execution.rate_limits),
    "rate-limit-keys": lambda operation, _: bool(operation.execution.rate_limits),
    "replay-protection": lambda operation, _: operation.execution.idempotency is not None,
    "audit": lambda operation, _: (
        operation.execution.audit is not None and operation.execution.audit.required
    ),
}

_NOT_BEHAVIOUR = frozenset({"documentation", "types", "validation", "testing"})
_BEHAVIOUR_SUBJECTS = frozenset({"operation", "view", "view.part", "workflow", "surface"})


def unhandled_security_rules(
    activation: str, pack: DryvPack, indexes: SemanticIndexes
) -> Iterator[Diagnostic]:
    if pack.info.purpose in _NOT_BEHAVIOUR or not any(
        selection.subject in _BEHAVIOUR_SUBJECTS for selection in pack.selections.values()
    ):
        return
    policies = {
        subject.identity.ref: subject.item
        for subject in indexes.selection.for_subject("policy")
        if isinstance(subject.item, Policy)
    }
    for subject in indexes.selection.for_subject("operation"):
        operation = subject.item
        if not isinstance(operation, Operation):
            continue
        for rule, declared in SECURITY_RULES.items():
            if rule in pack.capabilities.security or not declared(operation, policies):
                continue
            yield Diagnostic(
                severity="warning",
                code="planner.pack.security_unhandled",
                message=(
                    f"operation {subject.identity.ref!r} requires {rule}, but pack "
                    f"{activation!r} ({pack.key}) does not handle it, so its output does not "
                    f"enforce it; a pack that does declares capabilities.security: [{rule}]"
                ),
                source="pack",
            )
