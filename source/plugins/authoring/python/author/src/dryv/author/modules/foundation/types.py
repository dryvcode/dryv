"""Canonical type expressions. Canonical parameters are distinct from Python TypeVars."""

from __future__ import annotations

from builtins import tuple as Tuple
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Generic as TypedGeneric
from typing import Self, TypeVar, overload

from dryv.author.contracts import (
    ArrayTypeState,
    CanonicalValue,
    GenericApplicationState,
    LengthState,
    LiteralTypeState,
    NullableTypeState,
    ObjectTypeState,
    ParameterTypeState,
    PrimitiveTypeState,
    RecordTypeState,
    ReferenceTypeState,
    TupleTypeState,
    TypeExpressionState,
    UnionTypeState,
)
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.properties import (
    GenericApplicationProperty,
    GenericDefinitionProperty,
)
from dryv.author.modules.foundation.properties import TypeParameter as SDKParameter
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import PropertySpec, canonical_literal
from dryv.author.modules.schema.fields import ProjectionSchema, Schema, schema_ref

T = TypeVar("T")
U = TypeVar("U")
R = TypeVar("R")
K = TypeVar("K", bound=str)
V = TypeVar("V")
S = TypeVar("S", bound=Schema)


@dataclass(frozen=True)
class Parameter:
    name: str
    description: str | None = None

    def __post_init__(self) -> None:
        if not self.name.isidentifier():
            raise AuthoringError("Canonical type parameter needs an identifier")


@dataclass(frozen=True, init=False)
class TypeInfo:
    _state: TypeExpressionState
    _parameters: frozenset[Parameter]

    def __new__(cls) -> Self:
        raise TypeError("Use Type builders instead of serialized state")

    @classmethod
    def _of(
        cls, state: TypeExpressionState, parameters: frozenset[Parameter] = frozenset()
    ) -> Self:
        value = object.__new__(cls)
        object.__setattr__(value, "_state", state)
        object.__setattr__(value, "_parameters", parameters)
        return value


@dataclass(frozen=True, init=False)
class Type(TypeInfo, TypedGeneric[T]):
    @staticmethod
    def string() -> Type[str]:
        return Type[str]._of(PrimitiveTypeState("string"))

    @staticmethod
    def number() -> Type[float]:
        return Type[float]._of(PrimitiveTypeState("number"))

    @staticmethod
    def boolean() -> Type[bool]:
        return Type[bool]._of(PrimitiveTypeState("boolean"))

    @staticmethod
    @overload
    def ref(value: Property[R]) -> Type[R]: ...

    @staticmethod
    @overload
    def ref(value: type[S]) -> Type[S]: ...

    @staticmethod
    @overload
    def ref(value: ProjectionSchema) -> Type[Schema]: ...

    @staticmethod
    def ref(value: Property[R] | type[S] | ProjectionSchema) -> Type[R] | Type[S] | Type[Schema]:
        if isinstance(value, Property):
            return Type[R]._of(ReferenceTypeState(value.ref.ref()))
        if isinstance(value, ProjectionSchema):
            return Type[Schema]._of(ReferenceTypeState(schema_ref(value).ref()))
        return Type[S]._of(ReferenceTypeState(schema_ref(value).ref()))

    @staticmethod
    def literal(value: R) -> Type[R]:
        literal = canonical_literal(value)
        if isinstance(literal, (list, dict)):
            raise AuthoringError("Type literals must be scalar")
        return Type[R]._of(LiteralTypeState(literal))

    @staticmethod
    def parameter(value: Parameter) -> Type[CanonicalValue]:
        return Type[CanonicalValue]._of(ParameterTypeState(value.name), frozenset({value}))

    def array(self, *, min: int | None = None, max: int | None = None) -> Type[list[T]]:
        if (
            (min is not None and min < 0)
            or (max is not None and max < 0)
            or (min is not None and max is not None and min > max)
        ):
            raise AuthoringError("Invalid array bounds")
        return Type[list[T]]._of(
            ArrayTypeState(
                self._state, None if min is max is None else LengthState(min=min, max=max)
            ),
            self._parameters,
        )

    def nullable(self) -> Type[T | None]:
        return Type[T | None]._of(NullableTypeState(self._state), self._parameters)

    @staticmethod
    def record(keys: Type[K], values: Type[V]) -> Type[dict[K, V]]:
        return Type[dict[K, V]]._of(
            RecordTypeState(keys._state, values._state), keys._parameters | values._parameters
        )

    @staticmethod
    def tuple(*items: TypeInfo) -> Type[tuple[CanonicalValue, ...]]:
        if not items:
            raise AuthoringError("Tuple types require members")
        return Type[tuple[CanonicalValue, ...]]._of(
            TupleTypeState(tuple(item._state for item in items)),
            frozenset(p for item in items for p in item._parameters),
        )

    @staticmethod
    @overload
    def union(first: Type[R], second: Type[U], /) -> Type[R | U]: ...

    @staticmethod
    @overload
    def union(
        first: TypeInfo, second: TypeInfo, third: TypeInfo, /, *others: TypeInfo
    ) -> Type[CanonicalValue]: ...

    @staticmethod
    def union(
        first: Type[R] | TypeInfo, second: Type[U] | TypeInfo, /, *others: TypeInfo
    ) -> Type[R | U] | Type[CanonicalValue]:
        members = (first, second, *others)
        state = UnionTypeState(tuple(item._state for item in members))
        parameters = frozenset(p for item in members for p in item._parameters)
        return (
            Type[CanonicalValue]._of(state, parameters)
            if others
            else Type[R | U]._of(state, parameters)
        )

    @staticmethod
    def object(
        fields: Mapping[str, TypeInfo], *, optional: Tuple[str, ...] = ()
    ) -> Type[CanonicalValue]:
        if not fields or not set(optional) <= fields.keys() or len(set(optional)) != len(optional):
            raise AuthoringError("Object types need fields and distinct known optional members")
        if any(not name or not name.isidentifier() for name in fields):
            raise AuthoringError("Object field names must be identifiers")
        return Type[CanonicalValue]._of(
            ObjectTypeState(
                {name: item._state for name, item in fields.items()},
                tuple(name for name in fields if name not in optional),
            ),
            frozenset(p for item in fields.values() for p in item._parameters),
        )


class TypeCodec(TypeInfo):
    @staticmethod
    def state(value: TypeInfo) -> TypeExpressionState:
        return value._state

    @staticmethod
    def parameters(value: TypeInfo) -> frozenset[Parameter]:
        return value._parameters


@dataclass(frozen=True)
class Generic:
    ref: Ref
    parameters: tuple[Parameter, ...]

    def apply(self, *arguments: TypeInfo) -> PropertySpec[CanonicalValue]:
        if len(arguments) != len(self.parameters) or any(
            TypeCodec.parameters(argument) for argument in arguments
        ):
            raise AuthoringError(
                "Generic application needs a concrete argument for every parameter"
            )
        return PropertySpec(
            Application(self.ref, tuple(TypeCodec.state(item) for item in arguments))
        )


class Application(GenericApplicationProperty):
    def __init__(self, target: Ref, arguments: tuple[TypeExpressionState, ...]) -> None:
        super().__init__(target, ())
        self.arguments = arguments

    def to_state(self) -> GenericApplicationState:
        from dataclasses import replace

        return replace(super().to_state(), arguments=self.arguments)


def definition(parameters: tuple[Parameter, ...], body: TypeInfo) -> GenericDefinitionProperty:
    if not parameters or len({p.name for p in parameters}) != len(parameters):
        raise AuthoringError("Generic parameters must be nonempty and distinct")
    if not TypeCodec.parameters(body) <= set(parameters):
        raise AuthoringError("Generic body references an undeclared type parameter")
    return GenericDefinitionProperty(
        tuple(SDKParameter(p.name, p.description) for p in parameters), TypeCodec.state(body)
    )


__all__ = ["Generic", "Parameter", "Type"]
