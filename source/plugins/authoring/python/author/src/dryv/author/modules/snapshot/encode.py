"""Encode only registered authored contracts, with fresh identity state per capture."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from typing import cast

from dryv.author.contracts import AuthorState, CanonicalValue, DeclarationIdentity
from dryv.author.contracts.registry import SNAPSHOT_CONTRACTS


class _SnapshotEncoder:
    def __init__(self) -> None:
        self.identities: dict[int, int] = {}

    def encode(self, value: object) -> CanonicalValue:
        if isinstance(value, DeclarationIdentity):
            number = self.identities.setdefault(id(value), len(self.identities) + 1)
            return {"$identity": number, "$label": value.label}
        if (
            type(value) in SNAPSHOT_CONTRACTS
            and is_dataclass(value)
            and not isinstance(value, type)
        ):
            members: dict[str, CanonicalValue] = {
                member.name: self.encode(getattr(value, member.name)) for member in fields(value)
            }
            return {
                "$type": f"{type(value).__module__}:{type(value).__qualname__}",
                "$fields": members,
            }
        if isinstance(value, tuple):
            return {"$tuple": [self.encode(item) for item in cast(tuple[object, ...], value)]}
        if isinstance(value, list):
            return [self.encode(item) for item in cast(list[object], value)]
        if isinstance(value, Mapping):
            mapping = cast(Mapping[object, object], value)
            # Pair lists carry declaration order across the compiler process boundary.
            return {
                "$dict": [[self.encode(key), self.encode(item)] for key, item in mapping.items()]
            }
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        raise TypeError(
            f"unsupported author snapshot value {type(value).__module__}.{type(value).__qualname__}"
        )


def encode_snapshot(state: AuthorState) -> CanonicalValue:
    return _SnapshotEncoder().encode(state)
