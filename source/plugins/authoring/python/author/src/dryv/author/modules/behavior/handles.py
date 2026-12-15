"""Declaration-kind handles. Raw SDK references remain inside the adapter."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Generic, Protocol, Self, TypeVar

from dryv.author.contracts.behavior.operation import TrustedKeyState
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.contracts.foundation.vocabulary import PolicyRole, require_choice
from dryv.author.modules.behavior.behavior import PolicyDeclaration
from dryv.author.modules.behavior.metadata import BehaviorMetadata
from dryv.author.modules.foundation.contexts import Context, ScalarSlot
from dryv.author.modules.foundation.core import Ref
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.schema.fields import FieldInfo, ProjectionSchema, Schema, schema_ref

if TYPE_CHECKING:
    from dryv.author.modules.persistence.query import Parameters
    from dryv.author.modules.persistence.reads import Read

T = TypeVar("T")
HandleContext = TypeVar("HandleContext", bound=Context)
HandleValue = TypeVar("HandleValue")
HandleSchema = TypeVar("HandleSchema", bound=Schema)
CalculationType = TypeVar("CalculationType", covariant=True)
C = TypeVar("C", bound=Context, covariant=True)

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)


@dataclass(frozen=True, init=False)
class Failure(BehaviorMetadata):
    ref: Ref

    def __init__(self) -> None:
        raise TypeError("Register Failure declarations through their owning group")

    @classmethod
    def _of(cls, ref: Ref) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "ref", ref)
        return result


@dataclass(frozen=True, init=False)
class Policy(BehaviorMetadata, Generic[C]):
    ref: Ref
    context: type[C]

    def __init__(self) -> None:
        raise TypeError("Register Policy declarations through their owning group")

    @staticmethod
    def _of(ref: Ref, context: type[HandleContext]) -> Policy[HandleContext]:
        result: Policy[HandleContext] = object.__new__(Policy)
        object.__setattr__(result, "ref", ref)
        object.__setattr__(result, "context", context)
        return result

    def field(self, slot: ScalarSlot[T]) -> PolicyValue[T]:
        return PolicyValue(self, slot)

    def role(self, value: PolicyRole) -> Self:
        require_choice(value, PolicyRole)
        declaration = self.ref.declaration
        if not isinstance(declaration, PolicyDeclaration):
            raise AuthoringError("Expected an owned policy declaration")
        declaration.role(value.value)
        return self


@dataclass(frozen=True)
class EitherPolicy:
    policies: tuple[Policy[Context], ...]


def either(*policies: Policy[Context]) -> EitherPolicy:
    """Passing any one of these policies is enough."""

    if len({id(item) for item in policies}) < 2:
        raise AuthoringError("either needs at least two different policies")
    return EitherPolicy(policies)


def trusted(name: str) -> TrustedKeyState:
    """Name a trusted runtime value, such as the caller's address, to key a limit."""

    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        raise AuthoringError("a trusted value name has letters, digits and underscores")
    return TrustedKeyState(name)


@dataclass(frozen=True)
class PolicyValue(Generic[T]):
    policy: Policy[Context]
    slot: ScalarSlot[T]

    def __post_init__(self) -> None:
        if self.slot.owner is not self.policy.context:
            raise AuthoringError("Policy value slot belongs to a different context")


@dataclass(frozen=True, init=False)
class Expression(BehaviorMetadata, Generic[C]):
    ref: Ref
    context: type[C]
    _sources: tuple[FieldInfo, ...] = ()

    def __init__(self) -> None:
        raise TypeError("Register Expression declarations through their owning group")

    @staticmethod
    def _of(
        ref: Ref, context: type[HandleContext], sources: tuple[FieldInfo, ...]
    ) -> Expression[HandleContext]:
        result: Expression[HandleContext] = object.__new__(Expression)
        object.__setattr__(result, "ref", ref)
        object.__setattr__(result, "context", context)
        object.__setattr__(result, "_sources", sources)
        return result


@dataclass(frozen=True, init=False)
class ReadHandle:
    ref: Ref
    parameters: type[Parameters] | None = None
    _declaration: Read | None = None

    def __init__(self) -> None:
        raise TypeError("Register ReadHandle declarations through their owning group")

    @classmethod
    def _of(
        cls, ref: Ref, parameters: type[Parameters] | None, declaration: Read | None = None
    ) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "ref", ref)
        object.__setattr__(result, "parameters", parameters)
        object.__setattr__(result, "_declaration", declaration)
        return result


@dataclass(frozen=True, init=False)
class TransactionHandle(Generic[InputSchema, OutputSchema]):
    ref: Ref

    def __init__(self) -> None:
        raise TypeError("Register TransactionHandle declarations through their owning group")

    @classmethod
    def _of(cls, ref: Ref) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "ref", ref)
        return result


class ComputationContract(Protocol):
    @property
    def ref(self) -> Ref: ...

    @property
    def context(self) -> type[Context]: ...

    @property
    def _output_reference(self) -> Ref: ...

    @property
    def _output_schema(self) -> type[Schema] | ProjectionSchema | None: ...


@dataclass(frozen=True, init=False)
class Computation(BehaviorMetadata, Generic[C, T]):
    ref: Ref
    context: type[C]
    output: Property[T]
    _sources: tuple[FieldInfo, ...] = ()

    def __init__(self) -> None:
        raise TypeError("Register Computation declarations through their owning group")

    @property
    def _output_reference(self) -> Ref:
        return self.output.ref

    @property
    def _output_schema(self) -> type[Schema] | None:
        return self.output._shape

    @staticmethod
    def _of(
        ref: Ref,
        context: type[HandleContext],
        output: Property[HandleValue],
        sources: tuple[FieldInfo, ...],
    ) -> Computation[HandleContext, HandleValue]:
        result: Computation[HandleContext, HandleValue] = object.__new__(Computation)
        object.__setattr__(result, "ref", ref)
        object.__setattr__(result, "context", context)
        object.__setattr__(result, "output", output)
        object.__setattr__(result, "_sources", sources)
        return result


@dataclass(frozen=True, init=False)
class ObjectComputation(BehaviorMetadata, Generic[C, HandleSchema]):
    """A computation returning a registered schema, without a synthetic property."""

    ref: Ref
    context: type[C]
    output: type[HandleSchema] | ProjectionSchema
    _sources: tuple[FieldInfo, ...] = ()

    def __init__(self) -> None:
        raise TypeError("Register object computations through their owning group")

    @property
    def _output_reference(self) -> Ref:
        return schema_ref(self.output)

    @property
    def _output_schema(self) -> type[HandleSchema] | ProjectionSchema:
        return self.output

    @staticmethod
    def _of(
        ref: Ref,
        context: type[HandleContext],
        output: type[HandleSchema] | ProjectionSchema,
        sources: tuple[FieldInfo, ...],
    ) -> ObjectComputation[HandleContext, HandleSchema]:
        result: ObjectComputation[HandleContext, HandleSchema] = object.__new__(ObjectComputation)
        object.__setattr__(result, "ref", ref)
        object.__setattr__(result, "context", context)
        object.__setattr__(result, "output", output)
        object.__setattr__(result, "_sources", sources)
        return result


@dataclass(frozen=True, init=False)
class Calculation(BehaviorMetadata, Generic[CalculationType]):
    ref: Ref
    _sources: tuple[FieldInfo, ...]

    def __init__(self) -> None:
        raise TypeError("Register calculations through Group.computation")

    @classmethod
    def _of(cls, ref: Ref, sources: tuple[FieldInfo, ...]) -> Self:
        result = object.__new__(cls)
        object.__setattr__(result, "ref", ref)
        object.__setattr__(result, "_sources", sources)
        return result
