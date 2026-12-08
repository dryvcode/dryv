"""Reusable authored failure mappings."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Self, TypeVar

from dryv.author.contracts import DatabaseFailureState, HttpFailureState, RepresentationState
from dryv.author.modules.foundation.core import AuthoringError, Ref, as_decl_ref

T = TypeVar("T")


class FailureProfile:
    def __init__(self) -> None:
        self.http_mappings: list[HttpFailureState] = []
        self.database_mappings: list[DatabaseFailureState] = []

    def http(self, *mappings: HttpFailureState) -> Self:
        self.http_mappings.extend(mappings)
        return self

    def database(self, *mappings: DatabaseFailureState) -> Self:
        self.database_mappings.extend(mappings)
        return self


def failure_profile() -> FailureProfile:
    return FailureProfile()


def map_failure(
    failure: Ref, status: int, representation: RepresentationState | None = None
) -> HttpFailureState:
    if type(status) is not int or not 100 <= status <= 599:
        raise AuthoringError("HTTP failure status must be between 100 and 599")
    return HttpFailureState(
        failure=as_decl_ref(failure, frozenset({"failure"}), "HTTP failure"),
        status=status,
        representation=representation,
    )


def merge_failure_mappings(
    defaults: Sequence[T], local: Sequence[T], key: Callable[[T], Hashable]
) -> tuple[T, ...]:
    explicit = {key(mapping) for mapping in local}
    inherited: dict[Hashable, T] = {}
    for mapping in defaults:
        slot = key(mapping)
        if slot in explicit:
            continue
        if slot in inherited and inherited[slot] != mapping:
            raise AuthoringError(
                "Conflicting failure defaults. Supply an explicit operation mapping."
            )
        inherited[slot] = mapping
    return (*local, *inherited.values())
