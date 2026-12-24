"""Warn about security meanings that a pack's output would silently ignore."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.packs.document import SecurityRule
from dryv.engine.contracts.generation.usage.packs import PackActivation
from dryv.engine.contracts.semantic import DryvIR, Event, Operation, OperationInput, Policy, Schema
from dryv.engine.contracts.semantic.definitions.queries import (
    TEXT_MATCH_OPERATORS,
    Query,
    QueryAggregateSelection,
    QueryComparison,
    QueryCountSelection,
    QueryExistsSelection,
    QueryNullCheck,
    QueryParameter,
    leaf_conditions,
)
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.planning.selection import SemanticIndexes
from dryv.engine.modules.generation.planning.selection.index import IndexedSemanticSubject
from dryv.engine.modules.generation.planning.selection.matching import matches_selection
from dryv.engine.modules.semantic.operations import batch_selector

Policies = dict[str, Policy]


@dataclass(frozen=True)
class Declarations:
    """What a rule may need to follow from an operation."""

    ir: DryvIR
    policies: Policies
    queries: dict[str, Query | TransactionQuery]
    schemas: dict[str, Schema]


def _schema_choice(declared: OperationInput, schemas: dict[str, Schema]) -> str | None:
    if declared.schema_ is None:
        return None
    schema = schemas.get(declared.schema_.ref)
    return None if schema is None else schema.unknown_properties


def _inherited(reference: str, schemas: dict[str, Schema], setting: str) -> bool:
    """Whether a schema or an ancestor declares the setting."""

    seen: set[str] = set()
    while reference not in seen and (schema := schemas.get(reference)) is not None:
        seen.add(reference)
        if getattr(schema, setting):
            return True
        reference = "" if schema.extends is None else schema.extends.ref
    return False


def _touched(operation: Operation, queries: dict[str, Query | TransactionQuery]) -> Iterator[str]:
    if operation.mutation is not None:
        yield operation.mutation.target.ref
    if operation.query is not None:
        query = queries.get(operation.query.query.ref)
        if isinstance(query, Query):
            yield query.root.ref


def _parameters(
    operation: Operation, queries: dict[str, Query | TransactionQuery]
) -> Iterator[QueryParameter]:
    if operation.query is None:
        return
    query = queries.get(operation.query.query.ref)
    if isinstance(query, Query):
        yield from query.parameters.values()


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
SECURITY_RULES: dict[SecurityRule, Callable[[Operation, Declarations], bool]] = {
    "response-variants": lambda operation, _: (
        operation.facets.http is not None
        and any(output.member is not None for output in operation.facets.http.outputs)
    ),
    "authentication": lambda operation, _: bool(operation.access.authenticated),
    "policies": lambda operation, _: bool(operation.access.policies),
    "policy-decisions": lambda operation, declared: any(
        policy.decides is not None or policy.rule is not None
        for policy in _evaluated(operation, declared.policies)
    ),
    "policy-groups": lambda operation, _: any(
        len(group) > 1 for group in operation.access.requirements()
    ),
    "policy-inclusion": lambda operation, declared: any(
        item.ref in _included(declared.policies) for item in operation.access.policy_refs()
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
    "unknown-properties": lambda operation, declared: (
        operation.input is not None
        and (
            operation.input.unknown_properties or _schema_choice(operation.input, declared.schemas)
        )
        is not None
    ),
    "full-text": lambda operation, declared: (
        operation.query is not None
        and isinstance(query := declared.queries.get(operation.query.query.ref), Query)
        and query.full_text is not None
    ),
    "query-absent-empty": lambda operation, declared: any(
        parameter.absent == "empty" for parameter in _parameters(operation, declared.queries)
    ),
    "unique-rules": lambda operation, declared: (
        operation.mutation is not None
        and operation.mutation.kind in {"create", "update"}
        and _inherited(operation.mutation.target.ref, declared.schemas, "unique")
    ),
    "soft-delete": lambda operation, declared: any(
        _inherited(reference, declared.schemas, "soft_delete")
        for reference in _touched(operation, declared.queries)
    ),
    "schedules": lambda operation, _: operation.facets.schedule is not None,
    "background-jobs": lambda operation, _: operation.execution.job is not None,
    "approval": lambda operation, _: operation.execution.approval is not None,
    "replay-protection": lambda operation, _: operation.execution.idempotency is not None,
    "response-exclusion": lambda operation, _: any(
        binding.response.exclude
        for binding in (operation.facets.http.outputs if operation.facets.http else [])
    ),
    "credentials": lambda operation, _: (
        (http := operation.facets.http) is not None and bool(http.auth or http.issue or http.clear)
    ),
    # Not a security rule, but a pack that answers once would silently change the meaning.
    "streams": lambda operation, _: (
        (operation.output is not None and operation.output.stream is True)
        or any(port.stream for port in (operation.input.fields or [] if operation.input else []))
    ),
    # A pack that publishes nothing would silently drop the event and its delivery guarantee.
    "event-delivery": lambda operation, _: (
        bool(operation.emits) and (operation.query is not None or operation.mutation is not None)
    ),
    # A handwritten service raises its own events; no generated code can promise it does.
    "handwritten-events": lambda operation, _: (
        bool(operation.emits) and operation.query is None and operation.mutation is None
    ),
    "cache-isolation": lambda operation, _: (
        operation.execution.cache is not None or bool(operation.execution.invalidates)
    ),
    "audit": lambda operation, _: (
        operation.execution.audit is not None and operation.execution.audit.required
    ),
}


def _read(operation: Operation, declared: Declarations) -> Query | None:
    if operation.query is None:
        return None
    query = declared.queries.get(operation.query.query.ref)
    return query if isinstance(query, Query) else None


def _leaves(query: Query) -> list[QueryComparison]:
    return [item for item in leaf_conditions(query.where) if isinstance(item, QueryComparison)]


# What a server must carry out to keep a read's meaning. A client shows these as the fields they
# are; only a backend can ignore them, so only a backend that does not declare one is told.
SERVER_RULES: dict[SecurityRule, Callable[[Operation, Declarations], bool]] = {
    "batch-mutations": lambda operation, declared: (
        batch_selector(declared.ir, operation) is not None
    ),
    "read-paging": lambda operation, declared: (
        (query := _read(operation, declared)) is not None
        and (query.page is not None or query.keyset is not None or query.pages is not None)
    ),
    "read-bound": lambda operation, declared: (
        (query := _read(operation, declared)) is not None and query.most is not None
    ),
    "list-filters": lambda operation, declared: (
        (query := _read(operation, declared)) is not None
        and any(item.operator in {"in", "not-in"} for item in _leaves(query))
    ),
    "dynamic-reads": lambda operation, declared: (
        (query := _read(operation, declared)) is not None and query.dynamic is not None
    ),
    "query-conditions": lambda operation, declared: (
        (query := _read(operation, declared)) is not None
        and (
            any(not isinstance(item, QueryComparison | QueryNullCheck) for item in query.where)
            or any(item.operator in TEXT_MATCH_OPERATORS for item in _leaves(query))
        )
    ),
    "query-aggregates": lambda operation, declared: (
        (query := _read(operation, declared)) is not None
        and any(
            isinstance(item, QueryAggregateSelection | QueryExistsSelection | QueryCountSelection)
            for item in query.select.values()
        )
    ),
    "query-grouping": lambda operation, declared: (
        (query := _read(operation, declared)) is not None
        and (bool(query.group_by) or bool(query.distinct))
    ),
    "operation-paging": lambda operation, _: operation.paging is not None,
    "owner-assignment": lambda operation, _: (
        operation.owns is not None or operation.owns_output is not None
    ),
}

_NOT_BEHAVIOUR = frozenset({"documentation", "types", "validation", "testing"})
_BEHAVIOUR_SUBJECTS = frozenset({"operation", "view", "view.part", "workflow", "surface"})


APPLICATION_RULES: frozenset[SecurityRule] = frozenset({"relay"})

# Meanings declared by events rather than operations.
EVENT_RULES: dict[SecurityRule, Callable[[Event], bool]] = {
    "live-delivery": lambda event: event.live is not None,
}


def _unhandled_live_events(
    activation: str, pack: DryvPack, indexes: SemanticIndexes
) -> Iterator[Diagnostic]:
    for name, event in indexes.ir.events.items():
        for rule, declared in EVENT_RULES.items():
            if rule in pack.capabilities.security or not declared(event):
                continue
            yield Diagnostic(
                severity="warning",
                code="planner.pack.security_unhandled",
                message=(
                    f"event '#/events/{name}' requires {rule}, but pack {activation!r} "
                    f"({pack.key}) does not handle it, so its output streams nothing; a pack "
                    f"that does declares capabilities.security: [{rule}]"
                ),
                source="pack",
            )


def delegated_rules(
    activation: PackActivation, manifests: Mapping[str, DryvPack]
) -> frozenset[SecurityRule]:
    """Rules enforced by the packs this activation hands its operations to.

    A backend that binds `operation.usecase` or `operation.implementation` runs that pack's code, so
    the rules the bound pack declares count as handled.
    """

    bound = (
        activation.bind.get(slot) for slot in ("operation.usecase", "operation.implementation")
    )
    return frozenset(
        rule
        for reference in bound
        if reference is not None and reference.name in manifests
        for rule in manifests[reference.name].capabilities.security
    )


def selected_operations(
    pack: DryvPack, indexes: SemanticIndexes
) -> Iterator[IndexedSemanticSubject]:
    """A backend may select the same operation at several output scopes."""
    selections = [s for s in pack.selections.values() if s.subject == "operation"]
    for item in indexes.selection.for_subject("operation"):
        if not selections or any(matches_selection(item, s) for s in selections):
            yield item


def unhandled_security_rules(
    activation: str,
    pack: DryvPack,
    indexes: SemanticIndexes,
    delegated: frozenset[SecurityRule] = frozenset(),
) -> Iterator[Diagnostic]:
    if pack.info.purpose in _NOT_BEHAVIOUR or not any(
        selection.subject in _BEHAVIOUR_SUBJECTS for selection in pack.selections.values()
    ):
        return
    yield from _unhandled_live_events(activation, pack, indexes)
    if "relay" not in pack.capabilities.security:
        for operation_ref in sorted(indexes.relay_operations):
            yield Diagnostic(
                severity="warning",
                code="planner.pack.security_unhandled",
                message=f"operation {operation_ref!r} requires relay, but pack {activation!r} ({pack.key}) does not handle it; no relay is generated",
                source="pack",
            )
    policies = {
        subject.identity.ref: subject.item
        for subject in indexes.selection.for_subject("policy")
        if isinstance(subject.item, Policy)
    }
    declared_by = Declarations(
        ir=indexes.ir,
        policies=policies,
        queries={f"#/queries/{name}": query for name, query in indexes.ir.queries.items()},
        schemas={f"#/schemas/{name}": schema for name, schema in indexes.ir.schemas.items()},
    )
    subjects = (
        selected_operations(pack, indexes)
        if pack.info.purpose == "backend"
        else iter(indexes.selection.for_subject("operation"))
    )
    for subject in subjects:
        operation = subject.item
        if not isinstance(operation, Operation):
            continue
        rules = dict(SECURITY_RULES)
        if pack.info.purpose == "backend":
            rules.update(SERVER_RULES)
        for rule, declared in rules.items():
            if (
                rule in pack.capabilities.security
                or rule in delegated
                or not declared(operation, declared_by)
            ):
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
