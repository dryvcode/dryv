"""Warn about security meanings that a pack's output would silently ignore."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.packs.document import SecurityRule
from dryv.engine.contracts.semantic import Operation
from dryv.engine.modules.generation.planning.selection import SemanticIndexes

# A new security meaning is one name in SecurityRule and one line here.
SECURITY_RULES: dict[SecurityRule, Callable[[Operation], bool]] = {
    "authentication": lambda operation: operation.access.authenticated,
    "policies": lambda operation: bool(operation.access.policies),
    "record-scope": lambda operation: operation.scope is not None,
    "rate-limit": lambda operation: operation.execution.rate_limit is not None,
    "replay-protection": lambda operation: operation.execution.idempotency is not None,
    "audit": lambda operation: (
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
    for subject in indexes.selection.for_subject("operation"):
        operation = subject.item
        if not isinstance(operation, Operation):
            continue
        for rule, declared in SECURITY_RULES.items():
            if rule in pack.capabilities.security or not declared(operation):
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
