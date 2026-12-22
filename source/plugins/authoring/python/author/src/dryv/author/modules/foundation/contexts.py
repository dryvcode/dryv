"""Typed author-only context shapes and symbolic expression inputs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic, Literal, Self, TypeAlias, TypeVar, cast, overload

from dryv.author.contracts.schema.geometry import GeometryValue
from dryv.author.modules.behavior.expressions import ExpressionDeclaration
from dryv.author.modules.behavior.expressions import context as _context
from dryv.author.modules.behavior.expressions import expression as _expression
from dryv.author.modules.behavior.expressions import value as _value
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import canonical_literal
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    ProjectionSchema,
    Schema,
    field_shape,
    schema_ref,
)

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Calculation, Computation, Expression

T = TypeVar("T")
ScalarLiteral = TypeVar("ScalarLiteral", bound=str | int | float | bool | None)
FieldSchema = TypeVar("FieldSchema", bound=Schema)
S = TypeVar("S", bound=Schema)
C = TypeVar("C", bound="Context")


class Context:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Context,):
            raise AuthoringError("Context inheritance is unsupported")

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
            raise AuthoringError("A context slot cannot be reused")
        self.owner, self.name = owner, name

    def reference(self) -> Ref:
        raise NotImplementedError


class ScalarSlot(Slot, Generic[T]):
    def __init__(self, value: Property[T]) -> None:
        super().__init__()
        self.value = value

    def reference(self) -> Ref:
        return self.value.ref


class ObjectSlot(Slot, Generic[S]):
    def __init__(self, schema: type[S] | ProjectionSchema) -> None:
        super().__init__()
        self.schema = schema

    def reference(self) -> Ref:
        return schema_ref(self.schema)


@overload
def slot(value: Property[T]) -> ScalarSlot[T]: ...


@overload
def slot(value: type[Property[T]]) -> ScalarSlot[T]: ...


@overload
def slot(value: type[S]) -> ObjectSlot[S]: ...


@overload
def slot(value: ProjectionSchema) -> ObjectSlot[Schema]: ...


def slot(
    value: Property[T] | type[Property[T]] | type[S] | ProjectionSchema,
) -> ScalarSlot[T] | ObjectSlot[S]:
    if isinstance(value, type) and issubclass(value, Property):
        from dryv.author.modules.foundation.families import family_reference

        family = family_reference(value)
        value = Property[T](family.ref, family._shape)
    return ScalarSlot(value) if isinstance(value, Property) else ObjectSlot(value)


def slots(context: type[Context]) -> dict[str, Slot]:
    if context.__bases__ != (Context,):
        raise AuthoringError("Context declarations require a direct Context subclass")
    return {name: item for name, item in vars(context).items() if isinstance(item, Slot)}


@dataclass(frozen=True, init=False)
class Expr(Generic[T]):
    raw: ExpressionDeclaration
    _sources: tuple[FieldInfo, ...] = ()
    _contexts: tuple[type[Context], ...] = ()

    def __init__(self) -> None:
        raise TypeError("Obtain expressions through typed expression and context builders")

    @classmethod
    def _scalar(
        cls,
        raw: ExpressionDeclaration,
        sources: tuple[FieldInfo, ...] = (),
        *,
        contexts: tuple[type[Context], ...] = (),
    ) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "raw", raw)
        object.__setattr__(instance, "_sources", sources)
        object.__setattr__(instance, "_contexts", contexts)
        return instance

    def __bool__(self) -> bool:
        raise TypeError("Expressions cannot drive Python control flow")


NumericOperand: TypeAlias = Expr[int] | Expr[float] | Expr[int | float]
NumericResult: TypeAlias = Expr[int] | Expr[float]


@dataclass(frozen=True, init=False, kw_only=True)
class ObjectExpr(Expr[S]):
    schema: type[S] | ProjectionSchema
    context: str
    path: tuple[str, ...]
    _present: bool = True

    def __init__(self) -> None:
        raise TypeError("Obtain object expressions from typed context or field access")

    @classmethod
    def _of(
        cls,
        schema: type[S] | ProjectionSchema,
        context: str,
        path: tuple[str, ...] = (),
        sources: tuple[FieldInfo, ...] = (),
        *,
        present: bool = True,
        contexts: tuple[type[Context], ...] = (),
    ) -> Self:
        instance = object.__new__(cls)
        object.__setattr__(instance, "schema", schema)
        object.__setattr__(instance, "context", context)
        object.__setattr__(instance, "path", path)
        object.__setattr__(instance, "raw", _context(context, *path))
        object.__setattr__(instance, "_sources", sources)
        object.__setattr__(instance, "_contexts", contexts)
        object.__setattr__(instance, "_present", present)
        return instance

    @overload
    def field(self, field: Field[FieldSchema]) -> ObjectExpr[FieldSchema]: ...

    @overload
    def field(self, field: Field[T]) -> Expr[T]: ...

    def field(self, field: Field[T] | Field[FieldSchema]) -> Expr[T] | ObjectExpr[FieldSchema]:
        if not self._present:
            raise AuthoringError("Expression paths require a present named object")
        if isinstance(self.schema, ProjectionSchema):
            raise AuthoringError("Builder projection expressions do not expose inferred fields")
        if field.owner not in self.schema.__mro__:
            raise AuthoringError("Expression field belongs to a different value declaration")
        path = (*self.path, field.name)
        sources = self._sources or ((field,) if not self.path else ())
        shape = field_shape(field, optional=True)
        if shape is not None:
            return ObjectExpr[FieldSchema]._of(
                cast(type[FieldSchema] | ProjectionSchema, shape),
                self.context,
                path,
                sources,
                present=not field.spec.to_state().optional,
                contexts=self._contexts,
            )
        return Expr._scalar(_context(self.context, *path), sources, contexts=self._contexts)


class Environment(Generic[C]):
    def __init__(self, context: type[C]) -> None:
        self.context = context

    @overload
    def field(self, field: ScalarSlot[S]) -> ObjectExpr[S]: ...

    @overload
    def field(self, field: ScalarSlot[T]) -> Expr[T]: ...

    @overload
    def field(self, field: ObjectSlot[S]) -> ObjectExpr[S]: ...

    def field(
        self, field: ScalarSlot[T] | ScalarSlot[S] | ObjectSlot[S]
    ) -> Expr[T] | ObjectExpr[S]:
        if field.owner is not self.context:
            raise AuthoringError("Expression slot belongs to a different context")
        if isinstance(field, ObjectSlot):
            return ObjectExpr[S]._of(field.schema, field.name, contexts=(self.context,))
        shape = field.value._shape
        if shape is not None:
            return cast(
                Expr[T] | ObjectExpr[S],
                ObjectExpr[Schema]._of(shape, field.name, contexts=(self.context,)),
            )
        return Expr._scalar(_context(field.name), contexts=(self.context,))


def merge_sources(*groups: tuple[FieldInfo, ...]) -> tuple[FieldInfo, ...]:
    found: dict[tuple[type[Schema] | None, str], FieldInfo] = {}
    for group in groups:
        for field in group:
            found.setdefault((field.owner, field.name), field)
    return tuple(found.values())


def merge_contexts(*groups: tuple[type[Context], ...]) -> tuple[type[Context], ...]:
    return tuple(dict.fromkeys(owner for group in groups for owner in group))


class Expressions:
    @staticmethod
    @overload
    def reference(value: Calculation[T] | Computation[C, T]) -> Expr[T]: ...

    @staticmethod
    @overload
    def reference(value: Expression[C]) -> Expr[bool]: ...

    @staticmethod
    def reference(
        value: Calculation[T] | Computation[C, T] | Expression[C],
    ) -> Expr[T] | Expr[bool]:
        from dryv.author.modules.behavior.handles import Calculation, Computation, Expression

        if isinstance(value, Calculation):
            return Expr[T]._scalar(ExpressionDeclaration(value.ref.ref()), value._sources)
        if isinstance(value, Computation):
            return Expr[T]._scalar(
                ExpressionDeclaration(value.ref.ref()), value._sources, contexts=(value.context,)
            )
        if not isinstance(value, Expression):
            raise AuthoringError("Expression references require a calculation or condition")
        return Expr[bool]._scalar(
            ExpressionDeclaration(value.ref.ref()),
            value._sources,
            contexts=() if value.context is NoContext else (value.context,),
        )

    @staticmethod
    def now() -> Expr[str]:
        """Symbolic current instant; does not read the author's wall clock."""
        return Expr._scalar(_expression.now())

    @staticmethod
    def duration(
        *,
        years: int = 0,
        months: int = 0,
        days: int = 0,
        hours: int = 0,
        minutes: int = 0,
        seconds: int = 0,
        milliseconds: int = 0,
    ) -> Expr[str]:
        return Expr._scalar(
            _expression.duration(
                years=years,
                months=months,
                days=days,
                hours=hours,
                minutes=minutes,
                seconds=seconds,
                milliseconds=milliseconds,
            )
        )

    @staticmethod
    def in_time_zone(value: Expr[str], time_zone: str) -> Expr[str]:
        return Expr._scalar(
            _expression.in_time_zone(value.raw, time_zone), value._sources, contexts=value._contexts
        )

    @staticmethod
    def date(value: Expr[str]) -> Expr[str]:
        return Expr._scalar(_expression.date(value.raw), value._sources, contexts=value._contexts)

    @staticmethod
    def time(value: Expr[str]) -> Expr[str]:
        return Expr._scalar(_expression.time(value.raw), value._sources, contexts=value._contexts)

    @staticmethod
    def date_time(value: Expr[str]) -> Expr[str]:
        return Expr._scalar(
            _expression.date_time(value.raw), value._sources, contexts=value._contexts
        )

    @staticmethod
    def instant(value: Expr[str]) -> Expr[str]:
        return Expr._scalar(
            _expression.instant(value.raw), value._sources, contexts=value._contexts
        )

    @staticmethod
    def year_month(value: Expr[str]) -> Expr[str]:
        return Expr._scalar(
            _expression.year_month(value.raw), value._sources, contexts=value._contexts
        )

    @staticmethod
    @overload
    def area(field: Field[GeometryValue]) -> Expr[float]: ...

    @staticmethod
    @overload
    def area(field: Field[GeometryValue | None]) -> Expr[float | None]: ...

    @staticmethod
    def area(
        field: Field[GeometryValue] | Field[GeometryValue | None],
    ) -> Expr[float] | Expr[float | None]:
        require_geometry(field)
        raw = _expression.spatial("area", field.name)
        return (
            Expr[float | None]._scalar(raw, (field,))
            if field.spec.to_state().nullable
            else Expr[float]._scalar(raw, (field,))
        )

    @staticmethod
    @overload
    def centroid(field: Field[GeometryValue]) -> Expr[GeometryValue]: ...

    @staticmethod
    @overload
    def centroid(field: Field[GeometryValue | None]) -> Expr[GeometryValue | None]: ...

    @staticmethod
    def centroid(
        field: Field[GeometryValue] | Field[GeometryValue | None],
    ) -> Expr[GeometryValue] | Expr[GeometryValue | None]:
        require_geometry(field)
        raw = _expression.spatial("centroid", field.name)
        return (
            Expr[GeometryValue | None]._scalar(raw, (field,))
            if field.spec.to_state().nullable
            else Expr[GeometryValue]._scalar(raw, (field,))
        )

    @staticmethod
    @overload
    def envelope(field: Field[GeometryValue]) -> Expr[GeometryValue]: ...

    @staticmethod
    @overload
    def envelope(field: Field[GeometryValue | None]) -> Expr[GeometryValue | None]: ...

    @staticmethod
    def envelope(
        field: Field[GeometryValue] | Field[GeometryValue | None],
    ) -> Expr[GeometryValue] | Expr[GeometryValue | None]:
        require_geometry(field)
        raw = _expression.spatial("envelope", field.name)
        return (
            Expr[GeometryValue | None]._scalar(raw, (field,))
            if field.spec.to_state().nullable
            else Expr[GeometryValue]._scalar(raw, (field,))
        )

    @staticmethod
    @overload
    def value(value: ScalarLiteral) -> Expr[ScalarLiteral]: ...

    @staticmethod
    @overload
    def value(value: list[T]) -> Expr[list[T]]: ...

    @staticmethod
    @overload
    def value(value: tuple[T, ...]) -> Expr[tuple[T, ...]]: ...

    @staticmethod
    @overload
    def value(value: Mapping[str, T]) -> Expr[dict[str, T]]: ...

    @staticmethod
    def value(
        value: ScalarLiteral | list[T] | tuple[T, ...] | Mapping[str, T],
    ) -> Expr[ScalarLiteral] | Expr[list[T]] | Expr[tuple[T, ...]] | Expr[dict[str, T]]:
        # Literal contents are recursively validated and detached at this data boundary.
        literal = dict(value) if isinstance(value, Mapping) else value
        return Expr._scalar(_value(canonical_literal(literal)))

    @staticmethod
    @overload
    def equal(left: NumericOperand, right: NumericOperand) -> Expr[bool]: ...

    @staticmethod
    @overload
    def equal(left: Expr[T], right: Expr[None]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def equal(left: Expr[None], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def equal(left: Expr[T | None], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def equal(left: Expr[T], right: Expr[T | None]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def equal(left: Expr[T], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    def equal(
        left: Expr[T] | Expr[T | None] | Expr[None] | NumericOperand,
        right: Expr[T] | Expr[T | None] | Expr[None] | NumericOperand,
    ) -> Expr[bool]:
        return Expr._scalar(
            _expression.equal(left.raw, right.raw),
            merge_sources(left._sources, right._sources),
            contexts=merge_contexts(left._contexts, right._contexts),
        )

    @staticmethod
    @overload
    def not_equal(left: NumericOperand, right: NumericOperand) -> Expr[bool]: ...

    @staticmethod
    @overload
    def not_equal(left: Expr[T], right: Expr[None]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def not_equal(left: Expr[None], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def not_equal(left: Expr[T | None], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def not_equal(left: Expr[T], right: Expr[T | None]) -> Expr[bool]: ...

    @staticmethod
    @overload
    def not_equal(left: Expr[T], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    def not_equal(
        left: Expr[T] | Expr[T | None] | Expr[None] | NumericOperand,
        right: Expr[T] | Expr[T | None] | Expr[None] | NumericOperand,
    ) -> Expr[bool]:
        return Expr._scalar(
            _expression.not_equal(left.raw, right.raw),
            merge_sources(left._sources, right._sources),
            contexts=merge_contexts(left._contexts, right._contexts),
        )

    @staticmethod
    @overload
    def less_than(left: NumericOperand, right: NumericOperand) -> Expr[bool]: ...

    @staticmethod
    @overload
    def less_than(left: Expr[T], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    def less_than(left: Expr[T] | NumericOperand, right: Expr[T] | NumericOperand) -> Expr[bool]:
        return Expr._scalar(
            _expression.less_than(left.raw, right.raw),
            merge_sources(left._sources, right._sources),
            contexts=merge_contexts(left._contexts, right._contexts),
        )

    @staticmethod
    @overload
    def less_than_or_equal(left: NumericOperand, right: NumericOperand) -> Expr[bool]: ...

    @staticmethod
    @overload
    def less_than_or_equal(left: Expr[T], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    def less_than_or_equal(
        left: Expr[T] | NumericOperand, right: Expr[T] | NumericOperand
    ) -> Expr[bool]:
        return Expr._scalar(
            _expression.less_than_or_equal(left.raw, right.raw),
            merge_sources(left._sources, right._sources),
            contexts=merge_contexts(left._contexts, right._contexts),
        )

    @staticmethod
    @overload
    def greater_than(left: NumericOperand, right: NumericOperand) -> Expr[bool]: ...

    @staticmethod
    @overload
    def greater_than(left: Expr[T], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    def greater_than(left: Expr[T] | NumericOperand, right: Expr[T] | NumericOperand) -> Expr[bool]:
        return Expr._scalar(
            _expression.greater_than(left.raw, right.raw),
            merge_sources(left._sources, right._sources),
            contexts=merge_contexts(left._contexts, right._contexts),
        )

    @staticmethod
    @overload
    def greater_than_or_equal(left: NumericOperand, right: NumericOperand) -> Expr[bool]: ...

    @staticmethod
    @overload
    def greater_than_or_equal(left: Expr[T], right: Expr[T]) -> Expr[bool]: ...

    @staticmethod
    def greater_than_or_equal(
        left: Expr[T] | NumericOperand, right: Expr[T] | NumericOperand
    ) -> Expr[bool]:
        return Expr._scalar(
            _expression.greater_than_or_equal(left.raw, right.raw),
            merge_sources(left._sources, right._sources),
            contexts=merge_contexts(left._contexts, right._contexts),
        )

    @staticmethod
    @overload
    def add(left: Expr[str], right: Expr[str], *rest: Expr[str]) -> Expr[str]: ...

    @staticmethod
    @overload
    def add(left: Expr[int], right: Expr[int], *rest: Expr[int]) -> Expr[int]: ...

    @staticmethod
    @overload
    def add(left: Expr[float], right: NumericOperand, *rest: NumericOperand) -> Expr[float]: ...

    @staticmethod
    @overload
    def add(left: NumericOperand, right: Expr[float], *rest: NumericOperand) -> Expr[float]: ...

    @staticmethod
    @overload
    def add(
        left: NumericOperand,
        right: NumericOperand,
        *rest: NumericOperand,
    ) -> NumericResult: ...

    @staticmethod
    def add(
        left: NumericOperand | Expr[str],
        right: NumericOperand | Expr[str],
        *rest: NumericOperand | Expr[str],
    ) -> NumericResult | Expr[str]:
        return Expr._scalar(
            _expression.add(left.raw, right.raw, *(item.raw for item in rest)),
            merge_sources(left._sources, right._sources, *(item._sources for item in rest)),
            contexts=merge_contexts(
                left._contexts, right._contexts, *(item._contexts for item in rest)
            ),
        )

    @staticmethod
    @overload
    def subtract(left: Expr[str], right: Expr[str], *rest: Expr[str]) -> Expr[str]: ...

    @staticmethod
    @overload
    def subtract(left: Expr[int], right: Expr[int], *rest: Expr[int]) -> Expr[int]: ...

    @staticmethod
    @overload
    def subtract(
        left: Expr[float], right: NumericOperand, *rest: NumericOperand
    ) -> Expr[float]: ...

    @staticmethod
    @overload
    def subtract(
        left: NumericOperand, right: Expr[float], *rest: NumericOperand
    ) -> Expr[float]: ...

    @staticmethod
    @overload
    def subtract(
        left: NumericOperand,
        right: NumericOperand,
        *rest: NumericOperand,
    ) -> NumericResult: ...

    @staticmethod
    def subtract(
        left: NumericOperand | Expr[str],
        right: NumericOperand | Expr[str],
        *rest: NumericOperand | Expr[str],
    ) -> NumericResult | Expr[str]:
        return Expr._scalar(
            _expression.subtract(left.raw, right.raw, *(item.raw for item in rest)),
            merge_sources(left._sources, right._sources, *(item._sources for item in rest)),
            contexts=merge_contexts(
                left._contexts, right._contexts, *(item._contexts for item in rest)
            ),
        )

    @staticmethod
    @overload
    def multiply(left: Expr[int], right: Expr[int], *rest: Expr[int]) -> Expr[int]: ...

    @staticmethod
    @overload
    def multiply(
        left: Expr[float], right: NumericOperand, *rest: NumericOperand
    ) -> Expr[float]: ...

    @staticmethod
    @overload
    def multiply(
        left: NumericOperand, right: Expr[float], *rest: NumericOperand
    ) -> Expr[float]: ...

    @staticmethod
    @overload
    def multiply(
        left: NumericOperand, right: NumericOperand, *rest: NumericOperand
    ) -> NumericResult: ...

    @staticmethod
    def multiply(
        left: NumericOperand, right: NumericOperand, *rest: NumericOperand
    ) -> NumericResult:
        return Expr._scalar(
            _expression.multiply(left.raw, right.raw, *(item.raw for item in rest)),
            merge_sources(left._sources, right._sources, *(item._sources for item in rest)),
            contexts=merge_contexts(
                left._contexts, right._contexts, *(item._contexts for item in rest)
            ),
        )

    @staticmethod
    def divide(left: NumericOperand, right: NumericOperand, *rest: NumericOperand) -> Expr[float]:
        return Expr._scalar(
            _expression.divide(left.raw, right.raw, *(item.raw for item in rest)),
            merge_sources(left._sources, right._sources, *(item._sources for item in rest)),
            contexts=merge_contexts(
                left._contexts, right._contexts, *(item._contexts for item in rest)
            ),
        )

    @staticmethod
    def all_of(*values: Expr[bool]) -> Expr[bool]:
        return Expr._scalar(
            _expression.all_of(*(item.raw for item in values)),
            merge_sources(*(item._sources for item in values)),
            contexts=merge_contexts(*(item._contexts for item in values)),
        )

    @staticmethod
    def any_of(*values: Expr[bool]) -> Expr[bool]:
        return Expr._scalar(
            _expression.any_of(*(item.raw for item in values)),
            merge_sources(*(item._sources for item in values)),
            contexts=merge_contexts(*(item._contexts for item in values)),
        )

    @staticmethod
    def not_(value: Expr[bool]) -> Expr[bool]:
        return Expr._scalar(_expression.not_(value.raw), value._sources, contexts=value._contexts)

    @staticmethod
    def is_null(value: Expr[Any]) -> Expr[bool]:
        """True exactly when the value is null; never unknown."""
        return Expr._scalar(
            _expression.is_null(value.raw), value._sources, contexts=value._contexts
        )

    @staticmethod
    def is_not_null(value: Expr[Any]) -> Expr[bool]:
        return Expr._scalar(
            _expression.is_not_null(value.raw), value._sources, contexts=value._contexts
        )

    @staticmethod
    def is_empty(value: Expr[Any]) -> Expr[bool]:
        """True for an empty text or a collection with no member; unknown for a null value."""
        return Expr._scalar(
            _expression.is_empty(value.raw), value._sources, contexts=value._contexts
        )

    @staticmethod
    def exists(value: Expr[Any]) -> Expr[bool]:
        """True when the related record or collection member the value names is present."""
        return Expr._scalar(_expression.exists(value.raw), value._sources, contexts=value._contexts)

    @staticmethod
    def contains(value: Expr[str], operand: Expr[str] | str) -> Expr[bool]:
        """Case-sensitive text match; unknown when the value or operand is null."""
        return _text_match("contains", value, operand)

    @staticmethod
    def starts_with(value: Expr[str], operand: Expr[str] | str) -> Expr[bool]:
        return _text_match("starts_with", value, operand)

    @staticmethod
    def ends_with(value: Expr[str], operand: Expr[str] | str) -> Expr[bool]:
        return _text_match("ends_with", value, operand)

    @staticmethod
    def unknown(value: Expr[bool], outcome: Literal["false", "true"]) -> Expr[bool]:
        """Declare what unknown means where `value` decides something (default `"false"`)."""
        return Expr._scalar(
            _expression.unknown(value.raw, outcome), value._sources, contexts=value._contexts
        )


def _text_match(function: str, value: Expr[str], operand: Expr[str] | str) -> Expr[bool]:
    right = operand.raw if isinstance(operand, Expr) else operand
    sources, contexts = value._sources, value._contexts
    if isinstance(operand, Expr):
        sources = merge_sources(sources, operand._sources)
        contexts = merge_contexts(contexts, operand._contexts)
    raw = getattr(_expression, function)(value.raw, right)
    return Expr._scalar(raw, sources, contexts=contexts)


def require_geometry(field: FieldInfo) -> None:
    field.reference()
    state = field.spec.to_state()
    if state.geometry is None or state.array is not None or state.generated is not None:
        raise AuthoringError("Spatial calculations require a base geometry field")


expression = Expressions()
