"""Typed database activities; compilers resolve handles, Engine owns their meaning."""

from __future__ import annotations

from dataclasses import replace
from typing import Literal, Self

from dryv.author.contracts import (
    AssignmentState,
    CanonicalValue,
    DatabaseFailureKind,
    DatabaseFailureState,
    MutationFieldState,
    MutationState,
    OperationPortRefState,
    SchemaFieldRefState,
)
from dryv.author.modules.foundation.core import AuthoringError, Ref, as_decl_ref


def from_input(port: OperationPortRefState) -> AssignmentState:
    return AssignmentState("input", port=port)


def from_policy(policy: Ref, name: str) -> AssignmentState:
    return AssignmentState(
        "policy", policy=as_decl_ref(policy, frozenset({"policy"}), "assignment policy"), name=name
    )


def literal_assignment(value: CanonicalValue) -> AssignmentState:
    return AssignmentState("literal", value=value)


def generated_uuid() -> AssignmentState:
    return AssignmentState("uuid")


def current_instant() -> AssignmentState:
    return AssignmentState("now")


def increment(by: int = 1) -> AssignmentState:
    """`field = field + by` in an update (a version bump, a counter)."""
    if by == 0:
        raise AuthoringError("an increment must not be zero")
    return AssignmentState("increment", by=by)


def default_assignment() -> AssignmentState:
    return AssignmentState("default")


def assign(field: SchemaFieldRefState, value: AssignmentState) -> MutationFieldState:
    return MutationFieldState(field, value)


class MutationDeclaration:
    def __init__(
        self, kind: Literal["create", "update", "delete", "soft-delete"], target: Ref
    ) -> None:
        self._state = MutationState(
            kind, as_decl_ref(target, frozenset({"schema"}), "mutation target")
        )

    def select(self, *fields: MutationFieldState) -> Self:
        self._state = replace(self._state, select=fields)
        return self

    def set(self, *fields: MutationFieldState) -> Self:
        self._state = replace(self._state, assignments=fields)
        return self

    def returning(self, schema: Ref, *, envelope: str | None = None) -> Self:
        self._state = replace(
            self._state,
            returning=as_decl_ref(schema, frozenset({"schema"}), "returning schema"),
            envelope=envelope,
        )
        return self

    def on_conflict(self, action: Literal["ignore", "update"]) -> Self:
        self._state = replace(self._state, on_conflict=action)
        return self

    def succeed_if_missing(self) -> Self:
        self._state = replace(self._state, on_missing="succeed")
        return self

    def missing(self, failure: Ref) -> Self:
        self._state = replace(
            self._state, missing=as_decl_ref(failure, frozenset({"failure"}), "missing failure")
        )
        return self

    def to_state(self) -> MutationState:
        return self._state


class MutationFactory:
    def create(self, target: Ref) -> MutationDeclaration:
        return MutationDeclaration("create", target)

    def update(self, target: Ref) -> MutationDeclaration:
        return MutationDeclaration("update", target)

    def delete(self, target: Ref) -> MutationDeclaration:
        return MutationDeclaration("delete", target)

    def soft_delete(self, target: Ref) -> MutationDeclaration:
        return MutationDeclaration("soft-delete", target)


mutation = MutationFactory()


def database_failure(
    kind: DatabaseFailureKind,
    failure: Ref,
    *,
    field: SchemaFieldRefState | None = None,
    constraint: str | None = None,
) -> DatabaseFailureState:
    return DatabaseFailureState(
        kind, as_decl_ref(failure, frozenset({"failure"}), "database failure"), field, constraint
    )
