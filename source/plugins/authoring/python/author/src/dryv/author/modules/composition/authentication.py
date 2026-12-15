"""Resolve app, group and feature settings onto operations without mutating declarations.

Sign-in and rate limits take the closest setting: operation, feature, group and its parents, then
application. Policies accumulate, so a narrower scope cannot drop one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, TypeVar

from dryv.author.contracts import (
    AuthorState,
    DeclarationIdentity,
    DeclRef,
    OperationState,
    RateLimitState,
)
from dryv.author.modules.behavior.behavior import OperationDeclaration
from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import _App
    from dryv.author.modules.composition.registration import SourceGroup

T = TypeVar("T")


@dataclass(frozen=True)
class ApplicationDefault:
    name: str
    authenticated: bool
    policies: tuple[DeclRef, ...]
    rate_limit: RateLimitState | None
    groups: frozenset[str]


def _lineage(group: SourceGroup, groups: dict[str, SourceGroup]) -> tuple[SourceGroup, ...]:
    """The group followed by its parents."""

    lineage = [group]
    seen = {group.identity}
    while (parent := lineage[-1]._parent) is not None:
        composed = groups.get(parent.group_name())
        if composed is None or composed.identity is not parent.identity:
            raise AuthoringError("Settings default group parent is not composed")
        if composed.identity in seen:
            raise AuthoringError("Group parent cycle in scope settings")
        seen.add(composed.identity)
        lineage.append(composed)
    return tuple(lineage)


def _agreed(candidates: Sequence[tuple[str, T]], setting: str, operation: str) -> T | None:
    """The one value the applications declare, or a diagnostic when they disagree."""

    if any(value != candidates[0][1] for _, value in candidates):
        descriptions = ", ".join(f"{name}={value}" for name, value in candidates)
        raise AuthoringError(
            f"Operation {operation} has conflicting application {setting} defaults "
            f"({descriptions}); set an explicit group or operation requirement"
        )
    return candidates[0][1] if candidates else None


def resolve_settings(
    state: AuthorState, applications: tuple[_App, ...], groups: tuple[SourceGroup, ...]
) -> AuthorState:
    scopes = sorted(
        (
            ApplicationDefault(
                app._key,
                False if app.authentication_default is None else app.authentication_default,
                app._policies,
                app.rate_limit_default,
                frozenset(group.group_name() for group in app.source_groups()),
            )
            for app in applications
        ),
        key=lambda scope: scope.name,
    )
    groups_by_name = {group.group_name(): group for group in groups}
    operations = {
        declaration.identity: declaration
        for group in groups
        for registry, _, declaration, _ in group.entries()
        if registry == "operations" and isinstance(declaration, OperationDeclaration)
    }
    resolved: dict[DeclarationIdentity, OperationState] = {}
    for item in state.declarations:
        if not isinstance(item.state, OperationState):
            continue
        operation = operations[item.identity]
        name = f"{item.group}.{item.name}"
        feature = operation._feature
        lineage = _lineage(groups_by_name[item.group], groups_by_name)
        # Closest first.
        narrower = (*(() if feature is None else (feature,)), *lineage)
        composed = [scope for scope in scopes if item.group in scope.groups]

        requirement = operation._authenticated
        for scope in narrower:
            if requirement is None:
                requirement = scope.authentication_default
        if requirement is None:
            requirement = bool(
                _agreed(
                    [(scope.name, scope.authenticated) for scope in composed],
                    "authentication",
                    name,
                )
            )

        limit = item.state.execution.rate_limit
        for scope in narrower:
            if limit is None:
                limit = scope.rate_limit_default
        if limit is None:
            limit = _agreed(
                [(s.name, s.rate_limit) for s in composed if s.rate_limit is not None],
                "rate limit",
                name,
            )

        # An application that declares no policies adds none and does not conflict.
        shared = _agreed(
            [(s.name, frozenset(s.policies)) for s in composed if s.policies], "policy", name
        )
        policies = [
            *(next(s.policies for s in composed if s.policies) if shared else ()),
            *(ref for scope in reversed(narrower) for ref in scope._scope_policies),
            *item.state.access.policies,
        ]
        resolved[item.identity] = replace(
            item.state,
            access=replace(
                item.state.access,
                authenticated=requirement,
                policies=tuple(dict.fromkeys(policies)),
            ),
            execution=replace(item.state.execution, rate_limit=limit),
        )
    return replace(
        state,
        declarations=tuple(
            replace(item, state=resolved[item.identity]) if item.identity in resolved else item
            for item in state.declarations
        ),
    )
