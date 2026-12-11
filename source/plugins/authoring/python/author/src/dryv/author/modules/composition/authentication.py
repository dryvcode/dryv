"""Resolve explicitly authored authentication defaults without mutating declarations."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from dryv.author.contracts import AuthorState, DeclarationIdentity, OperationState
from dryv.author.modules.behavior.behavior import OperationDeclaration
from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import _App
    from dryv.author.modules.composition.registration import SourceGroup


@dataclass(frozen=True)
class ApplicationDefault:
    name: str
    authenticated: bool
    groups: frozenset[str]


def _group_default(group: SourceGroup, groups: dict[str, SourceGroup]) -> bool | None:
    seen: set[DeclarationIdentity] = set()
    current = group
    while True:
        if current.identity in seen:
            raise AuthoringError("Group parent cycle in authentication defaults")
        seen.add(current.identity)
        if current.authentication_default is not None:
            return current.authentication_default
        parent = current._parent
        if parent is None:
            return None
        composed = groups.get(parent.group_name())
        if composed is None or composed.identity is not parent.identity:
            raise AuthoringError("Authentication default group parent is not composed")
        current = composed


def resolve_authentication(
    state: AuthorState, applications: tuple[_App, ...], groups: tuple[SourceGroup, ...]
) -> AuthorState:
    scopes = tuple(
        ApplicationDefault(
            app._key,
            False if app.authentication_default is None else app.authentication_default,
            frozenset(group.group_name() for group in app.source_groups()),
        )
        for app in applications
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
        requirement = operation._authenticated
        if requirement is None:
            requirement = _group_default(groups_by_name[item.group], groups_by_name)
        if requirement is None:
            candidates = sorted(
                (scope.name, scope.authenticated) for scope in scopes if item.group in scope.groups
            )
            if len({value for _, value in candidates}) > 1:
                descriptions = ", ".join(f"{name}={value}" for name, value in candidates)
                raise AuthoringError(
                    f"Operation {item.group}.{item.name} has conflicting application authentication "
                    f"defaults ({descriptions}); set an explicit group or operation requirement"
                )
            requirement = candidates[0][1] if candidates else False
        resolved[item.identity] = replace(
            item.state, access=replace(item.state.access, authenticated=requirement)
        )
    return replace(
        state,
        declarations=tuple(
            replace(item, state=resolved[item.identity]) if item.identity in resolved else item
            for item in state.declarations
        ),
    )
