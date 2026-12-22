"""Author-side checks and the effective-decision report over a captured snapshot.

`explain_operation` answers where each decision of an operation comes from: the declaration that
supplied it, its place in the base chain and the source line that registered it. It reports names
and kinds only, never request values or credentials.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from dryv.author.contracts import (
    AuthorState,
    DeclarationIdentity,
    DeclRef,
    FailureState,
    OperationState,
    PolicyEitherState,
    PolicyState,
    QueryPolicyBindingState,
    RegisteredDeclaration,
    SourceLocation,
    StreamLimitsState,
)
from dryv.author.modules.foundation.core import AuthoringError


@dataclass(frozen=True)
class Decision:
    """One effective fact about a declaration and the declaration that supplied it."""

    subject: str
    aspect: str
    value: str
    source: str
    origin: SourceLocation | None = None


def _label(item: RegisteredDeclaration) -> str:
    return f"{item.group}.{item.name}"


def _index(state: AuthorState) -> dict[DeclarationIdentity, RegisteredDeclaration]:
    return {item.identity: item for item in state.declarations}


def _name(index: dict[DeclarationIdentity, RegisteredDeclaration], ref: DeclRef) -> str:
    found = index.get(ref.identity)
    return "<unregistered>" if found is None else _label(found)


def check_failure_codes(state: AuthorState) -> None:
    """A stable public code names one failure within its feature (or the group, when unowned).

    Features of one group may each declare their own `NotFound`; only failures that live side by
    side in one scope and share a code are ambiguous to a caller.
    """
    seen: dict[tuple[str, DeclarationIdentity | None, str], list[str]] = defaultdict(list)
    for item in state.declarations:
        if isinstance(item.state, FailureState):
            feature = item.state.feature
            seen[
                (item.group, None if feature is None else feature.identity, item.state.code)
            ].append(item.name)
    for (group, _feature, code), names in seen.items():
        if len(names) > 1:
            raise AuthoringError(
                f"Failures {', '.join(sorted(names))} in group {group!r} share the public code "
                f"{code!r}. Give each failure its own code."
            )


def _chain(
    index: dict[DeclarationIdentity, RegisteredDeclaration], start: RegisteredDeclaration
) -> list[RegisteredDeclaration]:
    chain = [start]
    current = start
    while isinstance(current.state, OperationState) and current.state.extends is not None:
        parent = index.get(current.state.extends.identity)
        if parent is None or parent in chain:
            break
        chain.append(parent)
        current = parent
    return chain


def explain_operation(state: AuthorState, group: str, name: str) -> tuple[Decision, ...]:
    """The effective, source-attributed decisions of `group.name`, inherited ones included."""
    index = _index(state)
    found = next(
        (
            item
            for item in state.declarations
            if item.kind == "operation" and item.group == group and item.name == name
        ),
        None,
    )
    if found is None:
        raise AuthoringError(f"No operation {group}.{name} is registered in this app")
    subject = _label(found)
    decisions: list[Decision] = []

    def add(aspect: str, value: str, owner: RegisteredDeclaration) -> None:
        source = "declared here" if owner is found else f"inherited from {_label(owner)}"
        decisions.append(Decision(subject, aspect, value, source, owner.origin))

    chain = _chain(index, found)
    for owner in chain:
        op = owner.state
        if not isinstance(op, OperationState):
            continue
        for policy in op.access.policies:
            members = policy.either if isinstance(policy, PolicyEitherState) else (policy,)
            names = " or ".join(_name(index, ref) for ref in members)
            add("policy", names, owner)
        for binding in op.scope.bindings if op.scope else ():
            add(
                "owner",
                f"{_name(index, binding.source.policy)} supplies {binding.source.name} "
                f"for {binding.target.field}",
                owner,
            )
        if op.query is not None:
            for parameter, bound in op.query.parameters.items():
                add("query parameter", f"{parameter} from {bound.kind}", owner)
        if op.paging is not None:
            add(
                "page",
                f"{op.paging.kind}, at most {op.paging.max_limit}"
                + (f", {op.paging.default_limit} by default" if op.paging.default_limit else ""),
                owner,
            )
        if op.mutation is not None:
            add("write", f"{op.mutation.kind} {_name(index, op.mutation.target)}", owner)
        for emission in op.emissions or ():
            add("event", _name(index, emission.event), owner)
        for failure in op.failures:
            add("failure", _name(index, failure), owner)
        execution = op.execution
        if execution.timeout is not None:
            add("timeout", f"{execution.timeout.seconds}s", owner)
        if execution.retry is not None:
            retry = execution.retry
            detail = f"{retry.max_attempts} attempts"
            if retry.growth == "exponential":
                detail += ", exponential"
            if retry.ceiling is not None:
                detail += f", capped at {retry.ceiling.seconds}s"
            if retry.deadline is not None:
                detail += f", timeout per {retry.deadline}"
            add("retry", detail, owner)
        if execution.cache is not None:
            add(
                "cache",
                f"{execution.cache.ttl.seconds}s, {'shared' if execution.cache.shared else 'private'}",
                owner,
            )
        for limit in execution.rate_limits:
            add("limit", f"{limit.limit} per {limit.window.seconds}s", owner)
        if execution.idempotency is not None:
            add("replay", f"retained {execution.idempotency.retention.seconds}s", owner)
        if execution.approval:
            expires = "" if execution.expiry is None else f", valid {execution.expiry.seconds}s"
            add("approval", f"{len(execution.approval)} confirmed inputs{expires}", owner)
        if op.cost is not None:
            add("cost", op.cost, owner)
        if execution.job is not None:
            add("background", "returns a job receipt", owner)
        facets = op.facets
        if facets.http is not None:
            add("http", f"{facets.http.method} {facets.http.path}", owner)
        if facets.rpc is not None:
            add("rpc", facets.rpc.method or "derived from feature and operation", owner)
        if facets.websocket is not None:
            add("websocket", facets.websocket.path, owner)
        if facets.schedule is not None:
            add("schedule", facets.schedule.schedule.kind, owner)
        if op.output_stream or any(port.stream for port in op.inputs):
            add("stream", "input" if any(p.stream for p in op.inputs) else "output", owner)
        if execution.stream is not None:
            add("stream limits", ", ".join(_stream_facts(execution.stream)) or "none set", owner)
    return tuple(decisions)


def _stream_facts(limits: StreamLimitsState) -> tuple[str, ...]:
    facts = (
        ("message_bytes", limits.message_bytes),
        ("messages", limits.messages),
        ("idle", None if limits.idle is None else f"{limits.idle.seconds}s"),
        ("buffer", limits.buffer),
        ("pressure", limits.pressure),
        ("half_close", limits.half_close),
        ("partial", limits.partial),
        ("resume", None if limits.resume is None else limits.resume.kind),
    )
    return tuple(f"{name} {value}" for name, value in facts if value is not None)


def policy_guarantees(state: AuthorState, operation: OperationState) -> set[DeclarationIdentity]:
    """Policies that pass on every path: required directly or included by one that is.

    A policy that appears only inside an `either` is not guaranteed, so its context slots must
    not be used unconditionally.
    """
    index = _index(state)
    guaranteed: set[DeclarationIdentity] = set()
    pending = [entry.identity for entry in operation.access.policies if isinstance(entry, DeclRef)]
    while pending:
        identity = pending.pop()
        if identity in guaranteed:
            continue
        guaranteed.add(identity)
        declared = index.get(identity)
        if declared is not None and isinstance(declared.state, PolicyState):
            pending.extend(ref.identity for ref in declared.state.includes or ())
    return guaranteed


def check_guaranteed_context(state: AuthorState) -> None:
    """A trusted value must come from a policy that passes on every allowed path.

    A provider that sits only in one branch of an `either` cannot supply a scope, query or other
    binding unconditionally. A scope binding marked `any_of` opts into branch-dependent values.
    """
    index = _index(state)
    for item in state.declarations:
        if not isinstance(item.state, OperationState):
            continue
        sure: set[DeclarationIdentity] = set()
        branch: set[DeclarationIdentity] = set()
        for owner in _chain(index, item):
            op = owner.state
            if not isinstance(op, OperationState):
                continue
            sure |= policy_guarantees(state, op)
            for entry in op.access.policies:
                if isinstance(entry, PolicyEitherState):
                    branch.update(ref.identity for ref in entry.either)
        used: list[DeclRef] = []
        op = item.state
        used.extend(
            binding.source.policy
            for binding in (op.scope.bindings if op.scope else ())
            if not binding.any_of
        )
        if op.query is not None:
            used.extend(
                bound.source.policy
                for bound in op.query.parameters.values()
                if isinstance(bound, QueryPolicyBindingState)
            )
        for ref in used:
            if ref.identity in branch and ref.identity not in sure:
                raise AuthoringError(
                    f"{_label(item)} takes a trusted value from {_name(index, ref)}, which is "
                    "required only on one branch of an either. Require it directly or include "
                    "it in a policy every path passes."
                )
