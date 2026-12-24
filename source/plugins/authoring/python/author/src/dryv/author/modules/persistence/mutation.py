"""Typed mutation assignments over the existing canonical persistence contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, Protocol, Self, TypeVar, overload

from dryv.author.contracts import (
    AssignmentState,
    DatabaseFailureKind,
    DatabaseFailureState,
    DeclRef,
    HttpFailureState,
    SchemaFieldRefState,
)
from dryv.author.modules.behavior.failure_profile import failure_profile
from dryv.author.modules.behavior.failure_profile import map_failure as _map_failure
from dryv.author.modules.behavior.handles import Failure, Policy
from dryv.author.modules.behavior.operations import InputField
from dryv.author.modules.foundation.contexts import Context, ScalarSlot
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.values import canonical_literal
from dryv.author.modules.interface.facets import Representation
from dryv.author.modules.persistence.persistence import assign as _assign
from dryv.author.modules.persistence.persistence import current_instant as _current_instant
from dryv.author.modules.persistence.persistence import database_failure as _database_failure
from dryv.author.modules.persistence.persistence import default_assignment as _default_assignment
from dryv.author.modules.persistence.persistence import from_input as _from_input
from dryv.author.modules.persistence.persistence import from_policy as _from_policy
from dryv.author.modules.persistence.persistence import generated_uuid as _generated_uuid
from dryv.author.modules.persistence.persistence import increment as _increment
from dryv.author.modules.persistence.persistence import literal_assignment as _literal_assignment
from dryv.author.modules.persistence.persistence import mutation
from dryv.author.modules.schema.fields import Field, FieldInfo, ProjectionSchema, Schema, schema_ref

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound=Context)


@dataclass(frozen=True)
class Assignment(Generic[T]):
    raw: AssignmentState
    owner: DeclRef | None = None
    _target: SchemaFieldRefState | None = None


def from_input(value: InputField[T]) -> Assignment[T]:
    return Assignment(_from_input(value.port), value.port.operation)


def from_policy(policy: Policy[C], slot: ScalarSlot[T]) -> Assignment[T]:
    if slot.owner is not policy.context:
        raise AuthoringError("Assignment slot belongs to a different policy")
    return Assignment(_from_policy(policy.ref, slot.name))


def literal_assignment(value: T) -> Assignment[T]:
    return Assignment(_literal_assignment(canonical_literal(value)))


def generated_uuid() -> Assignment[str]:
    return Assignment(_generated_uuid())


def current_instant() -> Assignment[str]:
    return Assignment(_current_instant())


def increment(by: int = 1) -> Assignment[int]:
    return Assignment(_increment(by))


def default_assignment(field: Field[T]) -> Assignment[T]:
    return Assignment(_default_assignment(), _target=field.reference())


@dataclass(frozen=True)
class MutationField:
    field: FieldInfo
    value: AssignmentInfo


class AssignmentInfo:
    """Internal erased assignment contract retains ownership and canonical kind."""

    def __init__(self, raw: AssignmentState, owner: DeclRef | None) -> None:
        self.raw, self.owner = raw, owner


class _AssignmentContract(Protocol):
    @property
    def raw(self) -> AssignmentState: ...

    @property
    def owner(self) -> DeclRef | None: ...

    @property
    def _target(self) -> SchemaFieldRefState | None: ...


@overload
def assign(field: Field[T | None], value: Assignment[T]) -> MutationField: ...


@overload
def assign(field: Field[T | None], value: Assignment[None]) -> MutationField: ...


@overload
def assign(field: Field[T], value: Assignment[T]) -> MutationField: ...


def assign(field: FieldInfo, value: _AssignmentContract) -> MutationField:
    target = field.reference()
    if value._target is not None and value._target != target:
        raise AuthoringError("Default assignment must refer to its target field")
    return MutationField(field, AssignmentInfo(value.raw, value.owner))


class Mutation:
    def __init__(self, kind: str, target: type[Schema]) -> None:
        if kind not in {"create", "update", "delete", "soft-delete"}:
            raise AuthoringError("Unknown mutation kind")
        self.schema = target
        factories = {
            "create": mutation.create,
            "update": mutation.update,
            "delete": mutation.delete,
            "soft-delete": mutation.soft_delete,
        }
        self.raw = factories[kind](schema_ref(target))

    @classmethod
    def create(cls, target: type[Schema]) -> Mutation:
        return cls("create", target)

    @classmethod
    def update(cls, target: type[Schema]) -> Mutation:
        return cls("update", target)

    @classmethod
    def delete(cls, target: type[Schema]) -> Mutation:
        return cls("delete", target)

    @classmethod
    def soft_delete(cls, target: type[Schema]) -> Mutation:
        return cls("soft-delete", target)

    def bindings(self, values: tuple[MutationField, ...]) -> None:
        if len({item.field.name for item in values}) != len(values):
            raise AuthoringError("Duplicate mutation field assignment")
        for item in values:
            if item.field.owner is not self.schema:
                raise AuthoringError("Mutation field belongs to a different schema")

    def owners(self) -> tuple[DeclRef, ...]:
        state = self.raw.to_state()
        return tuple(
            item.value.port.operation
            for item in (*state.select, *state.assignments)
            if item.value.port is not None
        )

    def select(self, *values: MutationField) -> Self:
        self.bindings(values)
        self.raw.select(*(_assign(item.field.reference(), item.value.raw) for item in values))
        return self

    def set(self, *values: MutationField) -> Self:
        self.bindings(values)
        self.raw.set(*(_assign(item.field.reference(), item.value.raw) for item in values))
        return self

    def returning(
        self, schema: type[Schema] | ProjectionSchema, *, envelope: str | None = None
    ) -> Self:
        self.raw.returning(schema_ref(schema), envelope=envelope)
        return self

    def on_conflict(self, action: Literal["ignore", "update"]) -> Self:
        self.raw.on_conflict(action)
        return self

    def succeed_if_missing(self) -> Self:
        self.raw.succeed_if_missing()
        return self

    def missing(self, failure: Failure) -> Self:
        self.raw.missing(failure.ref)
        return self


@dataclass(frozen=True)
class DatabaseFailure:
    raw: DatabaseFailureState


def database_failure(
    kind: DatabaseFailureKind,
    failure: Failure,
    *,
    field: FieldInfo | None = None,
    constraint: str | None = None,
) -> DatabaseFailure:
    return DatabaseFailure(
        _database_failure(
            kind,
            failure.ref,
            field=None if field is None else field.reference(),
            constraint=constraint,
        )
    )


@dataclass(frozen=True)
class HttpFailure:
    raw: HttpFailureState


def map_failure(
    failure: Failure, status: int, representation: Representation | None = None
) -> HttpFailure:
    return HttpFailure(
        _map_failure(
            failure.ref, int(status), None if representation is None else representation._state
        )
    )


class FailureProfile:
    def __init__(self) -> None:
        self.raw = failure_profile()

    def http(self, *values: HttpFailure) -> Self:
        self.raw.http(*(item.raw for item in values))
        return self

    def database(self, *values: DatabaseFailure) -> Self:
        self.raw.database(*(item.raw for item in values))
        return self


__all__ = [
    "Assignment",
    "DatabaseFailure",
    "FailureProfile",
    "HttpFailure",
    "Mutation",
    "MutationField",
    "assign",
    "current_instant",
    "database_failure",
    "default_assignment",
    "from_input",
    "from_policy",
    "generated_uuid",
    "increment",
    "literal_assignment",
    "map_failure",
]
