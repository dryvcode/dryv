"""Typed values and schema descriptors; all serialized state belongs to dryv.author."""

from __future__ import annotations

from builtins import float as Float
from builtins import tuple as Tuple
from collections.abc import Callable, Collection, Sequence
from copy import copy
from dataclasses import dataclass, replace
from enum import Enum
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Generic,
    Literal,
    Protocol,
    Self,
    TypeVar,
    cast,
    overload,
)

import dryv.author as author
from dryv.author.properties import (
    EnumProperty,
    NumberProperty,
    PropertyDeclaration,
    StringProperty,
    TemporalProperty,
)
from dryv.author.schemas import Projection
from dryv.author.state import (
    CanonicalValue,
    ExplanationKind,
    ProjectionUsageState,
    SchemaFieldRefState,
    SchemaFieldState,
    StringFormat,
)

from .origins import SourceGroup
from .vocabulary import SchemaRole, StringFilter, require_choice

if TYPE_CHECKING:
    from .contexts import Context
    from .contracts import Policy
    from .persistence import Relation, SchemaFacets

T = TypeVar("T")
Projected = TypeVar("Projected")
Element = TypeVar("Element", bound="str | int | Float | Enum | Schema | Collection[object]")
K = TypeVar("K", bound=str)
V = TypeVar("V")
A = TypeVar("A")
B = TypeVar("B")
C = TypeVar("C", bound="Composite")
LiteralValue = TypeVar("LiteralValue", bound=str | int | float | bool | None)
Numeric = TypeVar("Numeric", int, Float)
E = TypeVar("E", bound=Enum)
PropertyDeclarationType = TypeVar("PropertyDeclarationType", bound=PropertyDeclaration)
MAX_SCHEMA_INHERITANCE_DEPTH = 64
S = TypeVar("S", bound="Schema")


def canonical_literal(value: object) -> CanonicalValue:
    if isinstance(value, Enum):
        return canonical_literal(value.value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [canonical_literal(item) for item in cast(list[object] | tuple[object, ...], value)]
    if isinstance(value, dict):
        result: dict[str, CanonicalValue] = {}
        for key, item in cast(dict[object, object], value).items():
            if not isinstance(key, str):
                raise author.AuthoringError("Literal object keys must be strings")
            result[key] = canonical_literal(item)
        return result
    raise author.AuthoringError("Values must be canonical literals")


class PropertyCopy(PropertyDeclaration):
    @staticmethod
    def of(value: PropertyDeclarationType) -> PropertyDeclarationType:
        result = copy(value)
        result._explanations = list(value._explanations)
        return result


class FieldInspection(author.FieldSpec):
    @staticmethod
    def has_default(value: author.FieldSpec) -> bool:
        return value._has_default


@dataclass(frozen=True)
class PropertySpec(Generic[T]):
    declaration: PropertyDeclaration

    def description(self, value: str) -> PropertySpec[T]:
        return PropertySpec(PropertyCopy.of(self.declaration).description(value))

    def examples(self, *values: T) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).examples(*(canonical_literal(v) for v in values))
        )

    def tags(self, *values: str) -> PropertySpec[T]:
        return PropertySpec(PropertyCopy.of(self.declaration).tags(*values))

    def explain(self, kind: ExplanationKind, text: str) -> PropertySpec[T]:
        return PropertySpec(PropertyCopy.of(self.declaration).explain(kind, text))

    def deprecated(
        self, *, since: str, reason: str, replaced_by: Property[T] | None = None
    ) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).deprecated(
                since=since,
                reason=reason,
                replaced_by=None if replaced_by is None else replaced_by.ref,
            )
        )

    def removed(
        self, *, since: str, reason: str, replaced_by: Property[T] | None = None
    ) -> PropertySpec[T]:
        return PropertySpec(
            PropertyCopy.of(self.declaration).removed(
                since=since,
                reason=reason,
                replaced_by=None if replaced_by is None else replaced_by.ref,
            )
        )

    def length(
        self: PropertySpec[str],
        exact: int | None = None,
        *,
        min: int | None = None,
        max: int | None = None,
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, StringProperty):
            raise author.AuthoringError("length requires a string property")
        return PropertySpec(PropertyCopy.of(self.declaration).length(exact, min=min, max=max))

    def pattern(
        self: PropertySpec[str],
        *,
        match: tuple[str, ...] | None = None,
        starts: tuple[str, ...] | None = None,
        ends: tuple[str, ...] | None = None,
        allow: tuple[str, ...] | None = None,
        deny: tuple[str, ...] | None = None,
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, StringProperty):
            raise author.AuthoringError("pattern requires a string property")
        return PropertySpec(
            PropertyCopy.of(self.declaration).pattern(
                match=match, starts=starts, ends=ends, allow=allow, deny=deny
            )
        )

    def range(
        self: PropertySpec[Numeric],
        *,
        min: int | float | None = None,
        max: int | float | None = None,
    ) -> PropertySpec[Numeric]:
        if not isinstance(self.declaration, NumberProperty):
            raise author.AuthoringError("range requires a number property")
        return PropertySpec(PropertyCopy.of(self.declaration).range(min=min, max=max))

    def multiple_of(self: PropertySpec[Numeric], value: int | float) -> PropertySpec[Numeric]:
        if not isinstance(self.declaration, NumberProperty):
            raise author.AuthoringError("multiple_of requires a number property")
        return PropertySpec(PropertyCopy.of(self.declaration).multiple_of(value))

    def ordered(self, value: bool = True) -> PropertySpec[T]:
        if not isinstance(self.declaration, EnumProperty):
            raise author.AuthoringError("ordered requires an enum property")
        return PropertySpec(PropertyCopy.of(self.declaration).ordered(value))

    def precision(
        self: PropertySpec[str], value: Literal["second", "millisecond", "microsecond"]
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise author.AuthoringError("precision requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).precision(value))

    def between(
        self: PropertySpec[str], *, min: str | None = None, max: str | None = None
    ) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise author.AuthoringError("between requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).range(min=min, max=max))

    def past(self: PropertySpec[str]) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise author.AuthoringError("past requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).past())

    def future(self: PropertySpec[str]) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise author.AuthoringError("future requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).future())

    def zone(self: PropertySpec[str], value: str) -> PropertySpec[str]:
        if not isinstance(self.declaration, TemporalProperty):
            raise author.AuthoringError("zone requires a temporal property")
        return PropertySpec(PropertyCopy.of(self.declaration).time_zone(value))


@dataclass(frozen=True)
class PropertyInfo:
    ref: author.Ref


@dataclass(frozen=True)
class Property(PropertyInfo, Generic[T]):
    string: ClassVar[StringFactory]
    number: ClassVar[NumberFactory]
    temporal: ClassVar[TemporalFactory]

    @staticmethod
    def integer() -> PropertySpec[int]:
        return PropertySpec(author.prop.number.integer())

    @staticmethod
    def boolean() -> PropertySpec[bool]:
        return PropertySpec(author.prop.boolean())

    @staticmethod
    def literal(value: LiteralValue) -> PropertySpec[LiteralValue]:
        raw = canonical_literal(value)
        if isinstance(raw, (list, dict)):
            raise author.AuthoringError("Literal properties require scalar values")
        return PropertySpec(author.prop.literal(raw))

    @staticmethod
    def enum(value: type[E]) -> PropertySpec[E]:
        members: dict[str, str | int | Float] = {}
        for name, item in value.__members__.items():
            literal = canonical_literal(item.value)
            if not isinstance(literal, (str, int, Float)):
                raise author.AuthoringError("Enum values must be strings or numbers")
            members[name] = literal
        return PropertySpec(author.prop.enum(members))

    @staticmethod
    def record(keys: Property[K], values: Property[V]) -> PropertySpec[dict[K, V]]:
        return PropertySpec(author.prop.record(keys.ref, values.ref))

    @staticmethod
    def tuple(first: Property[A], second: Property[B]) -> PropertySpec[tuple[A, B]]:
        return PropertySpec(author.prop.tuple(first.ref, second.ref))

    @staticmethod
    def union(
        *, discriminant: str, first: Property[A], second: Property[B], names: Tuple[str, str]
    ) -> PropertySpec[A | B]:
        if len(set(names)) != 2:
            raise author.AuthoringError("Union member names must be distinct")
        return PropertySpec(
            author.prop.union(
                discriminant=discriminant, members={names[0]: first.ref, names[1]: second.ref}
            )
        )

    @staticmethod
    def composite(value: type[C]) -> PropertySpec[C]:
        if value.__bases__ != (Composite,):
            raise author.AuthoringError("Composites require a direct Composite subclass")
        if {"facets", "relations", "registration"}.intersection(vars(value)):
            raise author.AuthoringError(
                "A composite cannot declare schema facets, relations or registrations"
            )
        fields: dict[str, author.FieldSpec] = {}
        for name, member in vars(value).items():
            if not isinstance(member, Field):
                continue
            state = member.spec.to_state()
            allowed = SchemaFieldState(
                kind=state.kind,
                ref=state.ref,
                geometry=state.geometry,
                tags=state.tags,
                explanations=state.explanations,
                optional=state.optional,
                nullable=state.nullable,
                array=state.array,
            )
            if (
                state != allowed
                or member.source is not None
                or FieldInspection.has_default(member.spec)
            ):
                raise author.AuthoringError("A composite field cannot carry schema-only semantics")
            fields[name] = member.spec
        return PropertySpec(author.prop.composite(fields))


class NumberFactory:
    def integer(
        self, *, bits: int | None = None, unsigned: bool | None = None
    ) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.integer(bits=bits, unsigned=unsigned))

    def decimal(self, *, precision: int, scale: int) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.decimal(precision=precision, scale=scale))

    def float(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.float())

    def double(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.double())

    def int8(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.int8())

    def int16(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.int16())

    def int32(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.int32())

    def int64(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.int64())

    def uint8(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.uint8())

    def uint16(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.uint16())

    def uint32(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.uint32())

    def uint64(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.uint64())

    def positive_integer(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.positive_integer())

    def non_negative_integer(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.non_negative_integer())

    def negative_integer(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.negative_integer())

    def non_positive_integer(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.non_positive_integer())

    def port(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.port())

    def http_status(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.http_status())

    def counter(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.counter())

    def year(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.year())

    def month(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.month())

    def day(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.day())

    def hour(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.hour())

    def minute(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.minute())

    def second(self) -> PropertySpec[int]:
        return PropertySpec(author.prop.number.second())

    def float32(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.float32())

    def float64(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.float64())

    def positive(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.positive())

    def negative(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.negative())

    def ratio(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.ratio())

    def non_negative(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.non_negative())

    def non_positive(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.non_positive())

    def percentage(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.percentage())

    def probability(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.probability())

    def latitude(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.latitude())

    def longitude(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.longitude())

    def quantity(self) -> PropertySpec[Float]:
        return PropertySpec(author.prop.number.quantity())


class StringFactory:
    def __call__(
        self, *, min_length: int | None = None, max_length: int | None = None
    ) -> PropertySpec[str]:
        value = author.prop.string()
        if min_length is not None or max_length is not None:
            value.length(min=min_length, max=max_length)
        return PropertySpec(value)

    def format(self, value: StringFormat) -> PropertySpec[str]:
        return PropertySpec(author.prop.string.format(value))

    def uuid(self) -> PropertySpec[str]:
        return PropertySpec(author.prop.string.uuid())


class TemporalFactory:
    def date(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("date"))

    def time(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("time"))

    def datetime(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("date-time"))

    def instant(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("instant"))

    def zoned(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("zoned-date-time"))

    def duration(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("duration"))

    def yearmonth(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("year-month"))

    def monthday(self) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("month-day"))

    def interval(self, point: Property[str]) -> PropertySpec[str]:
        return PropertySpec(TemporalProperty("interval", point=point.ref))


Property.string = StringFactory()
Property.number = NumberFactory()
Property.temporal = TemporalFactory()


class PropertyFactory:
    string = Property.string
    number = Property.number
    temporal = Property.temporal
    composite = staticmethod(Property.composite)
    record = staticmethod(Property.record)
    tuple = staticmethod(Property.tuple)
    union = staticmethod(Property.union)
    boolean = staticmethod(Property.boolean)

    def literal(self, value: LiteralValue) -> PropertySpec[LiteralValue]:
        return Property.literal(value)

    enum = staticmethod(Property.enum)

    def integer(self) -> PropertySpec[int]:
        return Property.integer()


class Schema:
    """A declaration, never a record instance. Subclassing maps to canonical extends."""

    registration: ClassVar[Registration | None] = None

    @classmethod
    def facets(cls) -> SchemaFacets:
        from .persistence import SchemaFacets

        return SchemaFacets()

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return ()

    def __new__(cls) -> Self:
        raise TypeError("Schema classes describe software; they are not runtime records")


class Composite(Schema):
    """Structured value declaration; never registered as a canonical schema."""


class Input(Schema):
    """Author-only named field-port declaration, never a canonical schema."""


class FieldInfo(Protocol):
    name: str
    owner: type[Schema] | None
    spec: author.FieldSpec
    source: FieldInfo | None
    usage: ProjectionUsageState

    def reference(self) -> SchemaFieldRefState: ...


class Field(Generic[T]):
    @overload
    def __init__(self, value: Property[T]) -> None: ...

    @overload
    def __init__(self: Field[S], value: type[S] | Callable[[], type[S]]) -> None: ...

    def __init__(self, value: Property[T] | type[Schema] | Callable[[], type[Schema]]) -> None:
        if isinstance(value, Property):
            self.spec = author.field(value.ref)
        elif isinstance(value, type):
            self.spec = author.field(lambda: schema_ref(value))
        else:
            self.spec = author.field(lambda: schema_ref(value()))
        self.name = ""
        self.owner: type[Schema] | None = None
        self.source: FieldInfo | None = None
        self.usage = ProjectionUsageState()

    @staticmethod
    def project(value: Field[Projected]) -> Field[Projected]:
        """Select a source field without inventing a new property or losing its value type."""
        projected = copy(value)
        projected.spec = copy(value.spec)
        projected.name = ""
        projected.owner = None
        projected.source = value
        return projected

    @classmethod
    def _from_spec(cls, spec: author.FieldSpec, *, source: FieldInfo | None = None) -> Field[T]:
        value = object.__new__(cls)
        value.spec = spec
        value.name = ""
        value.owner = None
        value.source = source
        value.usage = ProjectionUsageState()
        return value

    def __set_name__(self, owner: type[Schema], name: str) -> None:
        if self.owner is not None:
            raise author.AuthoringError(
                "A field descriptor cannot be reused; construct Field(...) again"
            )
        self.owner = owner
        self.name = name

    def __get__(self, instance: object, owner: type[Schema]) -> Field[T]:
        if owner is self.owner:
            return self
        bound = Field[T]._from_spec(self.spec, source=self.source)
        bound.name = self.name
        bound.owner = owner
        bound.usage = self.usage
        return bound

    def reference(self) -> SchemaFieldRefState:
        if self.owner is None:
            raise author.AuthoringError("A field must belong to a registered schema")
        return schema_ref(self.owner).field(self.name)

    def require_modifiable(self) -> None:
        if self.source is not None:
            raise author.AuthoringError(
                "Projected fields cannot be modified; configure the source schema"
            )

    def default(self, value: T) -> Field[T]:
        self.require_modifiable()
        if value is None:
            raise author.AuthoringError(
                "An explicit null default cannot be preserved by the current authored-state codec"
            )
        spec = copy(self.spec).default(canonical_literal(value))
        return Field[T]._from_spec(spec, source=self.source)

    def nullable(self) -> Field[T | None]:
        value = Field[T | None]._from_spec(copy(self.spec).nullable(), source=self.source)
        value.usage = replace(self.usage, nullable=True) if self.source is not None else self.usage
        return value

    def optional(self) -> Field[T]:
        value = Field[T]._from_spec(copy(self.spec).optional(), source=self.source)
        value.usage = replace(self.usage, optional=True) if self.source is not None else self.usage
        return value

    def array(self: Field[Element]) -> Field[list[Element]]:
        state = self.spec.to_state()
        if state.array is not None:
            raise author.AuthoringError("Field array usage cannot be nested; use a type expression")
        if state.nullable:
            raise author.AuthoringError(
                "Apply array() before nullable() to preserve whole-array typing"
            )
        value = Field[list[Element]]._from_spec(copy(self.spec).array(), source=self.source)
        value.usage = (
            replace(self.usage, array=value.spec.to_state().array)
            if self.source is not None
            else self.usage
        )
        return value

    def system(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).system(), source=self.source)

    def query(self: Field[str], *, filter: Sequence[StringFilter]) -> Field[str]:
        self.require_modifiable()
        return Field[str]._from_spec(
            copy(self.spec).query(filter=tuple(item.value for item in filter)), source=self.source
        )

    def policy(
        self, *, read: Policy[Context] | None = None, write: Policy[Context] | None = None
    ) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            copy(self.spec).policy(
                read=None if read is None else read.ref, write=None if write is None else write.ref
            )
        )

    def required(self) -> Field[T]:
        value = Field[T]._from_spec(copy(self.spec).required(), source=self.source)
        value.usage = replace(self.usage, optional=False) if self.source is not None else self.usage
        return value

    def create_only(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).create_only())

    def context(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).context())

    def transition(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).transition())

    def sensitive(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).sensitive())

    def description(self, value: str) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).description(value))

    def tags(self, *values: str) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(copy(self.spec).tags(*values))


@overload
def field(value: Property[T]) -> Field[T]: ...


@overload
def field(value: type[S] | Callable[[], type[S]]) -> Field[S]: ...


def field(value: Property[T] | type[S] | Callable[[], type[S]]) -> Field[T] | Field[S]:
    return Field(value)


def project_field(value: Field[T]) -> Field[T]:
    return Field.project(value)


# Class inspection is a parsing boundary; dynamic Python attributes become named contracts here.
def local_fields(schema: type[Schema]) -> dict[str, FieldInfo]:
    return {name: item for name, item in vars(schema).items() if isinstance(item, Field)}


def fields_of(schema: type[Schema]) -> dict[str, FieldInfo]:
    names = {name for base in schema.__mro__ for name in local_fields(base)}
    return {name: cast(FieldInfo, getattr(schema, name)) for name in sorted(names)}


@dataclass(frozen=True)
class Registration:
    group: SourceGroup
    raw: author.SchemaDeclaration


def declaration(schema: type[Schema]) -> author.SchemaDeclaration:
    registration = vars(schema).get("registration")
    if not isinstance(registration, Registration):
        raise author.AuthoringError(f"Schema {schema.__name__} has not been registered")
    return registration.raw


@dataclass(frozen=True)
class ProjectionSchema:
    """Registered schema handle; builder selections do not invent Python members."""

    raw: author.SchemaDeclaration


def schema_ref(schema: type[Schema] | ProjectionSchema) -> author.SchemaRef:
    return (
        schema.raw.as_ref()
        if isinstance(schema, ProjectionSchema)
        else declaration(schema).as_ref()
    )


def register_schema(
    group: SourceGroup,
    name: str,
    schema: type[S],
    *,
    projection: Projection | None = None,
    owner: author.FeatureDeclaration | None = None,
    role: SchemaRole | None = None,
    abstract: bool = False,
) -> type[S]:
    if role is not None:
        require_choice(role, SchemaRole)
    if isinstance(vars(schema).get("registration"), Registration):
        raise author.AuthoringError(f"Schema {schema.__name__} is already registered")
    if len(schema.__bases__) != 1 or not issubclass(schema.__bases__[0], Schema):
        raise author.AuthoringError("Schema inheritance requires one Schema parent")
    depth = sum(1 for base in schema.__mro__ if base is not Schema and issubclass(base, Schema))
    if depth > MAX_SCHEMA_INHERITANCE_DEPTH:
        raise author.AuthoringError(
            f"Schema inheritance exceeds {MAX_SCHEMA_INHERITANCE_DEPTH} authored levels"
        )
    parent = schema.__bases__[0]
    if parent is not Schema:
        declaration(parent)
        overlap = set(fields_of(parent)) & set(vars(schema))
        if overlap:
            raise author.AuthoringError(f"Inherited fields cannot be redefined: {sorted(overlap)}")
    fields = local_fields(schema)
    if set(fields) & {"facets", "relations", "registration"}:
        raise author.AuthoringError(
            "Field names cannot replace reserved schema methods: facets, relations, registration"
        )
    if not fields and parent is Schema and not abstract:
        raise author.AuthoringError("A schema class must declare fields")
    raw = author.schema(
        {name: item.spec for name, item in fields.items()} if projection is None else {}
    )
    raw.abstract(abstract)
    if parent is not Schema:
        raw.extends(schema_ref(parent))
    if role is not None:
        raw.role(role.value)
    if projection is not None:
        raw.projection(projection)
    group.register("schemas", name, raw, owner)
    group.record(raw)
    schema.registration = Registration(group, raw)
    group.schemas_by_class[schema] = raw
    return schema
