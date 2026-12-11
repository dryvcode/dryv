"""Snapshot boundary: reject references outside the explicitly composed graph."""

from collections.abc import Iterator
from copy import deepcopy
from dataclasses import fields, is_dataclass
from typing import cast

from dryv.author.contracts import AuthorState, DeclRef
from dryv.author.modules.foundation.core import AuthoringError


def references(value: object) -> Iterator[DeclRef]:
    """Structural traversal is confined to the authored-state serialization boundary."""
    if isinstance(value, DeclRef):
        yield value
    elif is_dataclass(value) and not isinstance(value, type):
        for member in fields(value):
            yield from references(getattr(value, member.name))
    elif isinstance(value, dict):
        for child in cast(dict[object, object], value).values():
            yield from references(child)
    elif isinstance(value, (list, tuple)):
        for child in cast(list[object] | tuple[object, ...], value):
            yield from references(child)


def validate_references(state: AuthorState) -> None:
    reachable = {item.identity for item in state.declarations}
    reachable.update(item.identity for item in state.groups)
    reachable.update(item.identity for item in state.root_applications)
    for ref in references(state):
        if ref.identity not in reachable:
            raise AuthoringError(
                f"Referenced {ref.kind} registration is not reachable from this app"
            )


def detach_snapshot(state: AuthorState) -> AuthorState:
    """Detach mutable literal containers while retaining explicit declaration identities."""
    identities = {item.identity for item in state.declarations}
    identities.update(item.identity for item in state.groups)
    identities.update(item.identity for item in state.root_applications)
    return deepcopy(state, {id(identity): identity for identity in identities})
