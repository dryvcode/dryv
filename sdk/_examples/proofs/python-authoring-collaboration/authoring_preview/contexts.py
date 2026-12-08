"""Typed author-only context shapes and symbolic expression inputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Self, TypeVar, overload

import dryv.author as author

from .foundation import Field, Property, Schema, schema_ref

T = TypeVar("T")
N = TypeVar("N", int, float)
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound="Context")


class Context:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Context,):
            raise author.AuthoringError("Context inheritance is unsupported")

    def __new__(cls) -> Self:
        raise TypeError("Contexts are declarations, not records")


class NoContext(Context):
    """Explicit absent context; policies do not acquire contexts by default."""


class Slot:
    def __init__(self) -> None:
        self.name = ""
        self.owner: type[Context] | None = None

    def __set_name__(self, owner: type[Context], name: str) -> None:
        if self.owner is not None:
            raise author.AuthoringError("A context slot cannot be reused")
        self.owner, self.name = owner, name

    def reference(self) -> author.Ref:
        raise NotImplementedError


class ScalarSlot(Slot, Generic[T]):
    def __init__(self, value: Property[T]) -> None:
        super().__init__()
        self.value = value

    def reference(self) -> author.Ref:
        return self.value.ref


class ObjectSlot(Slot, Generic[S]):
    def __init__(self, schema: type[S]) -> None:
        super().__init__()
        self.schema = schema

    def reference(self) -> author.Ref:
        return schema_ref(self.schema)


@overload
def slot(value: Property[T]) -> ScalarSlot[T]: ...


@overload
def slot(value: type[S]) -> ObjectSlot[S]: ...


def slot(value: Property[T] | type[S]) -> ScalarSlot[T] | ObjectSlot[S]:
    return ScalarSlot(value) if isinstance(value, Property) else ObjectSlot(value)


def slots(context: type[Context]) -> dict[str, Slot]:
    if context.__bases__ != (Context,):
        raise author.AuthoringError("Context declarations require a direct Context subclass")
    return {name: item for name, item in vars(context).items() if isinstance(item, Slot)}


@dataclass(frozen=True)
class Expr(Generic[T]):
    raw: author.ExpressionDeclaration

    def __bool__(self) -> bool:
        raise TypeError("Expressions cannot drive Python control flow")


@dataclass(frozen=True)
class ObjectExpr(Generic[S]):
    schema: type[S]
    context: str

    def field(self, field: Field[T]) -> Expr[T]:
        if field.owner is not self.schema:
            raise author.AuthoringError("Expression field belongs to a different schema")
        return Expr(author.context(self.context, field.name))

    def __bool__(self) -> bool:
        raise TypeError("Expressions cannot drive Python control flow")


class Environment(Generic[C]):
    def __init__(self, context: type[C]) -> None:
        self.context = context

    @overload
    def field(self, field: ScalarSlot[T]) -> Expr[T]: ...

    @overload
    def field(self, field: ObjectSlot[S]) -> ObjectExpr[S]: ...

    def field(self, field: ScalarSlot[T] | ObjectSlot[S]) -> Expr[T] | ObjectExpr[S]:
        if field.owner is not self.context:
            raise author.AuthoringError("Expression slot belongs to a different context")
        if isinstance(field, ObjectSlot):
            return ObjectExpr(field.schema, field.name)
        return Expr(author.context(field.name))


class Expressions:
    @staticmethod
    def value(value: T) -> Expr[T]:
        from typing import cast

        from dryv.author.state import CanonicalValue

        if value is not None and not isinstance(value, (str, bool, int, float)):
            raise author.AuthoringError("Expression literals must be canonical scalars")
        return Expr(author.value(cast(CanonicalValue, value)))

    @staticmethod
    def equal(left: Expr[T], right: Expr[T]) -> Expr[bool]:
        return Expr(author.expression.equal(left.raw, right.raw))

    @staticmethod
    def not_equal(left: Expr[T], right: Expr[T]) -> Expr[bool]:
        return Expr(author.expression.not_equal(left.raw, right.raw))

    @staticmethod
    def less_than(left: Expr[T], right: Expr[T]) -> Expr[bool]:
        return Expr(author.expression.less_than(left.raw, right.raw))

    @staticmethod
    def less_than_or_equal(left: Expr[T], right: Expr[T]) -> Expr[bool]:
        return Expr(author.expression.less_than_or_equal(left.raw, right.raw))

    @staticmethod
    def greater_than(left: Expr[T], right: Expr[T]) -> Expr[bool]:
        return Expr(author.expression.greater_than(left.raw, right.raw))

    @staticmethod
    def greater_than_or_equal(left: Expr[T], right: Expr[T]) -> Expr[bool]:
        return Expr(author.expression.greater_than_or_equal(left.raw, right.raw))

    @staticmethod
    def add(left: Expr[N], right: Expr[N]) -> Expr[N]:
        return Expr(author.expression.add(left.raw, right.raw))

    @staticmethod
    def subtract(left: Expr[N], right: Expr[N]) -> Expr[N]:
        return Expr(author.expression.subtract(left.raw, right.raw))

    @staticmethod
    def multiply(left: Expr[N], right: Expr[N]) -> Expr[N]:
        return Expr(author.expression.multiply(left.raw, right.raw))

    @staticmethod
    def divide(left: Expr[N], right: Expr[N]) -> Expr[float]:
        return Expr(author.expression.divide(left.raw, right.raw))

    @staticmethod
    def all_of(*values: Expr[bool]) -> Expr[bool]:
        return Expr(author.expression.all_of(*(item.raw for item in values)))

    @staticmethod
    def any_of(*values: Expr[bool]) -> Expr[bool]:
        return Expr(author.expression.any_of(*(item.raw for item in values)))

    @staticmethod
    def not_(value: Expr[bool]) -> Expr[bool]:
        return Expr(author.expression.not_(value.raw))


expression = Expressions()
