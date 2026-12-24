"""Typed property authoring contracts and construction."""

from __future__ import annotations

from builtins import float as Float
from builtins import tuple as Tuple
from dataclasses import dataclass
from enum import Enum
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Generic,
    Literal,
    Protocol,
    TypeVar,
    cast,
    overload,
)

from dryv.author.contracts import (
    CanonicalValue,
    EnumMemberState,
    SchemaFieldState,
)
from dryv.author.modules.foundation.core import AuthoringError, Ref, require_text
from dryv.author.modules.foundation.enum_registration import EnumRule
from dryv.author.modules.foundation.families import FamilyContract
from dryv.author.modules.foundation.number import NumberFactory
from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.foundation.rules import Range, Size
from dryv.author.modules.foundation.string import StringFactory
from dryv.author.modules.foundation.temporal import TemporalFactory
from dryv.author.modules.foundation.values import (
    A,
    B,
    C,
    E,
    EnumSpec,
    FilePropertySpec,
    K,
    LiteralValue,
    NumberSpec,
    PropertyInfo,
    PropertySpec,
    S,
    T,
    TemporalSpec,
    V,
    canonical_literal,
)
from dryv.author.modules.schema.schemas import FieldSpec

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Expression
    from dryv.author.modules.foundation.contexts import Context
    from dryv.author.modules.schema.fields import ProjectionSchema, Schema


SecondSchema = TypeVar("SecondSchema", bound="Schema")


def property_reference(value: PropertyInfo | type[Schema] | ProjectionSchema) -> Ref:
    from dryv.author.modules.schema.fields import schema_ref

    return value.ref if isinstance(value, PropertyInfo) else schema_ref(value)


@dataclass(frozen=True)
class Member(Generic[E]):
    value: E
    title: str | None = None
    description: str | None = None

    def __post_init__(self) -> None:
        if self.title is not None:
            require_text(self.title, "enum member title")
        if self.description is not None:
            require_text(self.description, "enum member description")


class VariantInfo(Protocol):
    @property
    def name(self) -> str: ...

    def _reference(self) -> Ref: ...


@dataclass(frozen=True, init=False)
class Variant(Generic[T]):
    name: str
    _ref: Ref

    @overload
    def __init__(self, name: str, value: Property[T]) -> None: ...

    @overload
    def __init__(self: Variant[S], name: str, value: type[S]) -> None: ...

    def __init__(self, name: str, value: Property[T] | type[Schema]) -> None:
        from dryv.author.modules.schema.fields import schema_ref

        object.__setattr__(self, "name", require_text(name, "union variant name"))
        object.__setattr__(
            self, "_ref", value.ref if isinstance(value, Property) else schema_ref(value)
        )

    def _reference(self) -> Ref:
        return self._ref


@dataclass(frozen=True)
class Property(PropertyInfo, FamilyContract[T], Generic[T]):
    string: ClassVar[StringFactory]
    number: ClassVar[NumberFactory]
    temporal: ClassVar[TemporalFactory]

    @staticmethod
    def integer(*, range: Range | None = None, description: str | None = None) -> NumberSpec[int]:
        spec: NumberSpec[int] = NumberSpec(prop.number.integer())
        if range is not None:
            spec = spec.range(**range.given())
        return spec if description is None else spec.description(description)

    @staticmethod
    def instant(
        *, precision: Literal["second", "millisecond", "microsecond"] | None = None
    ) -> TemporalSpec:
        spec = Property.temporal.instant()
        return spec if precision is None else spec.precision(precision)

    @staticmethod
    def boolean() -> PropertySpec[bool]:
        return PropertySpec(prop.boolean())

    @staticmethod
    def file(
        *media: str | tuple[str, ...],
        kinds: tuple[str, ...] | tuple[tuple[str, ...], ...] | None = None,
        size: Size | None = None,
        description: str | None = None,
    ) -> FilePropertySpec:
        """A file of the given media types, in one call: `Property.file(kinds=(PDF,), size=Size(max=...))`.

        The media types are positional or `kinds=`, a group such as `PDF` or a single type; `size`
        limits the bytes. A file property is the finite content; whether it travels as multipart
        or a download is the transport's choice.
        """
        chosen = (*media, *(kinds or ()))
        names = [n for kind in chosen for n in ((kind,) if isinstance(kind, str) else kind)]
        spec = FilePropertySpec(prop.file(tuple(dict.fromkeys(names)), None))
        if size is not None:
            given = size.given()
            if "max" not in given:
                raise AuthoringError("Size needs a max in bytes")
            spec = spec.size(max=given["max"])
        return spec if description is None else spec.description(description)

    @staticmethod
    def json(
        document: type[Schema] | ProjectionSchema | None = None,
    ) -> PropertySpec[object]:
        """A value that is a JSON document, optionally of a declared schema."""
        from dryv.author.modules.schema.fields import schema_ref

        return PropertySpec(prop.json(None if document is None else schema_ref(document)))

    @staticmethod
    def literal(value: LiteralValue) -> PropertySpec[LiteralValue]:
        raw = canonical_literal(value)
        if isinstance(raw, (list, dict)):
            raise AuthoringError("Literal properties require scalar values")
        return PropertySpec(prop.literal(raw))

    @staticmethod
    @overload
    def enum() -> EnumRule: ...

    @staticmethod
    @overload
    def enum(
        value: type[E], *, members: tuple[Member[E], ...] = (), ordered: bool = False
    ) -> EnumSpec[E]: ...

    @staticmethod
    def enum(
        value: type[E] | None = None,
        *,
        members: tuple[Member[E], ...] = (),
        ordered: bool = False,
    ) -> EnumSpec[E] | EnumRule:
        """An enum of `value`, or with no argument the rule for a class that lists its values."""
        if value is None:
            if members or ordered:
                raise AuthoringError("Enum metadata and order need the enum they describe")
            return EnumRule()
        metadata: dict[str, Member[E]] = {}
        for member in members:
            if type(member.value) is not value:
                raise AuthoringError("Enum metadata belongs to a different enum")
            if member.value.name in metadata:
                raise AuthoringError("Duplicate enum metadata")
            metadata[member.value.name] = member
        declarations: dict[str, EnumMemberState] = {}
        for name, item in value.__members__.items():
            literal = canonical_literal(item.value)
            if not isinstance(literal, (str, int, Float)):
                raise AuthoringError("Enum values must be strings or numbers")
            annotation = metadata.get(name)
            declarations[name] = EnumMemberState(
                value=literal,
                title=None if annotation is None else annotation.title,
                description=None if annotation is None else annotation.description,
            )
        spec: EnumSpec[E] = EnumSpec(prop.enum(declarations), _value_type=value)
        return spec.ordered(True) if ordered else spec

    @staticmethod
    @overload
    def record(
        keys: Property[K] | type[Property[K]], values: Property[V]
    ) -> PropertySpec[dict[K, V]]: ...

    @staticmethod
    @overload
    def record(
        keys: Property[K] | type[Property[K]], values: type[S]
    ) -> PropertySpec[dict[K, S]]: ...

    @staticmethod
    @overload
    def record(
        keys: Property[K] | type[Property[K]], values: ProjectionSchema
    ) -> PropertySpec[dict[K, Schema]]: ...

    @staticmethod
    def record(
        keys: Property[K] | type[Property[K]], values: Property[V] | type[S] | ProjectionSchema
    ) -> PropertySpec[dict[K, V]] | PropertySpec[dict[K, S]] | PropertySpec[dict[K, Schema]]:
        from dryv.author.modules.schema.fields import ProjectionSchema, Schema, schema_ref

        keys = cast("Property[K]", _registered(keys))
        values = cast("Property[V] | type[S] | ProjectionSchema", _registered(values))
        if isinstance(values, ProjectionSchema):
            return PropertySpec[dict[K, Schema]](prop.record(keys.ref, schema_ref(values)))
        if isinstance(values, Property):
            return PropertySpec[dict[K, V]](prop.record(keys.ref, values.ref))
        return PropertySpec[dict[K, S]](prop.record(keys.ref, schema_ref(values)))

    @staticmethod
    @overload
    def tuple(first: ProjectionSchema, /) -> PropertySpec[tuple[Schema]]: ...

    @staticmethod
    @overload
    def tuple(
        first: ProjectionSchema, second: ProjectionSchema, /
    ) -> PropertySpec[tuple[Schema, Schema]]: ...

    @staticmethod
    @overload
    def tuple(
        first: ProjectionSchema, second: Property[B] | type[SecondSchema], /
    ) -> PropertySpec[tuple[Schema, B | SecondSchema]]: ...

    @staticmethod
    @overload
    def tuple(
        first: Property[A] | type[S], second: ProjectionSchema, /
    ) -> PropertySpec[tuple[A | S, Schema]]: ...

    @staticmethod
    @overload
    def tuple(first: Property[A] | type[S], /) -> PropertySpec[tuple[A | S]]: ...

    @staticmethod
    @overload
    def tuple(
        first: Property[A] | type[S], second: Property[B] | type[SecondSchema], /
    ) -> PropertySpec[tuple[A | S, B | SecondSchema]]: ...

    @staticmethod
    @overload
    def tuple(
        first: PropertyInfo | type[Schema] | ProjectionSchema,
        second: PropertyInfo | type[Schema] | ProjectionSchema,
        third: PropertyInfo | type[Schema] | ProjectionSchema,
        /,
        *remaining: PropertyInfo | type[Schema] | ProjectionSchema,
    ) -> PropertySpec[tuple[CanonicalValue, ...]]: ...

    @staticmethod
    def tuple(
        first: Property[A] | type[S] | ProjectionSchema | PropertyInfo,
        second: Property[B] | type[SecondSchema] | ProjectionSchema | PropertyInfo | None = None,
        /,
        *remaining: PropertyInfo | type[Schema] | ProjectionSchema,
    ) -> (
        PropertySpec[tuple[A | S]]
        | PropertySpec[tuple[Schema]]
        | PropertySpec[tuple[Schema, Schema]]
        | PropertySpec[tuple[Schema, B | SecondSchema]]
        | PropertySpec[tuple[A | S, Schema]]
        | PropertySpec[tuple[A | S, B | SecondSchema]]
        | PropertySpec[tuple[CanonicalValue, ...]]
    ):
        from dryv.author.modules.schema.fields import ProjectionSchema, Schema

        if second is None:
            if isinstance(first, ProjectionSchema):
                return PropertySpec[tuple[Schema]](prop.tuple(property_reference(first)))
            return PropertySpec[tuple[A | S]](prop.tuple(property_reference(first)))
        if not remaining:
            raw = prop.tuple(property_reference(first), property_reference(second))
            if isinstance(first, ProjectionSchema) and isinstance(second, ProjectionSchema):
                return PropertySpec[tuple[Schema, Schema]](raw)
            if isinstance(first, ProjectionSchema):
                return PropertySpec[tuple[Schema, B | SecondSchema]](raw)
            if isinstance(second, ProjectionSchema):
                return PropertySpec[tuple[A | S, Schema]](raw)
            return PropertySpec[tuple[A | S, B | SecondSchema]](
                prop.tuple(property_reference(first), property_reference(second))
            )
        return PropertySpec[tuple[CanonicalValue, ...]](
            prop.tuple(
                property_reference(first),
                property_reference(second),
                *(property_reference(member) for member in remaining),
            )
        )

    @staticmethod
    @overload
    def union(
        *, discriminant: str, first: Property[A], second: Property[B], names: Tuple[str, str]
    ) -> PropertySpec[A | B]: ...

    @staticmethod
    @overload
    def union(
        *,
        discriminant: str,
        members: Tuple[VariantInfo, ...],
        representation: Literal["adjacent", "internal"] | None = None,
    ) -> PropertySpec[CanonicalValue]: ...

    @staticmethod
    def union(
        *,
        discriminant: str,
        first: Property[A] | None = None,
        second: Property[B] | None = None,
        names: Tuple[str, str] | None = None,
        members: Tuple[VariantInfo, ...] | None = None,
        representation: Literal["adjacent", "internal"] | None = None,
    ) -> PropertySpec[A | B] | PropertySpec[CanonicalValue]:
        if members is not None:
            if first is not None or second is not None or names is not None:
                raise AuthoringError("Use named variants or the typed pair form, not both")
            if len({member.name for member in members}) != len(members):
                raise AuthoringError("Union member names must be distinct")
            return PropertySpec[CanonicalValue](
                prop.union(
                    discriminant=discriminant,
                    representation=representation,
                    members={member.name: member._reference() for member in members},
                )
            )
        if first is None or second is None or names is None:
            raise AuthoringError("Union requires explicit named variants")
        if len(set(names)) != 2 or any(not name.strip() for name in names):
            raise AuthoringError("Union member names must be distinct and nonempty")
        return PropertySpec[A | B](
            prop.union(
                discriminant=discriminant,
                representation=representation,
                members={names[0]: first.ref, names[1]: second.ref},
            )
        )

    @staticmethod
    def composite(
        value: type[C], *, invariants: Tuple[Expression[Context], ...] = ()
    ) -> PropertySpec[C]:
        from dryv.author.modules.schema.fields import Composite, Field, FieldInspection

        if value.__bases__ != (Composite,):
            raise AuthoringError("Composites require a direct Composite subclass")
        if "invariants" in vars(value):
            raise AuthoringError(
                "Composite invariants use expression handles in Property.composite(..., invariants=...); named schema requirements cannot be discarded"
            )
        if {"facets", "relations", "registration"}.intersection(vars(value)):
            raise AuthoringError(
                "A composite cannot declare schema facets, relations or registrations"
            )
        fields: dict[str, FieldSpec] = {}
        for name, member in vars(value).items():
            if not isinstance(member, Field):
                continue
            state = member.spec.to_state()
            allowed = SchemaFieldState(
                kind=state.kind,
                ref=state.ref,
                geometry=state.geometry,
                tags=state.tags,
                roles=state.roles,
                notes=state.notes,
                optional=state.optional,
                nullable=state.nullable,
                array=state.array,
            )
            if (
                state != allowed
                or member.source is not None
                or FieldInspection.has_default(member.spec)
            ):
                raise AuthoringError("A composite field cannot carry schema-only semantics")
            fields[name] = member.spec
        return PropertySpec(
            prop.composite(fields).invariants(*(rule.ref for rule in invariants)), _shape=value
        )


Property.string = StringFactory()

Property.number = NumberFactory()

Property.temporal = TemporalFactory()


class RuleProperty(Property[T]):
    """What `@group.property(rule) class Name` gives back: the value, and its variants by name.

    Only the type checker sees the variants this way; a misspelt name fails when compiling.
    """

    if TYPE_CHECKING:

        def __getattr__(self, name: str) -> Property[T]: ...


class PropertyFactory:
    string = Property.string
    number = Property.number
    temporal = Property.temporal
    composite = staticmethod(Property.composite)
    record = staticmethod(Property.record)
    tuple = staticmethod(Property.tuple)
    union = staticmethod(Property.union)
    boolean = staticmethod(Property.boolean)
    file = staticmethod(Property.file)
    json = staticmethod(Property.json)

    def literal(self, value: LiteralValue) -> PropertySpec[LiteralValue]:
        return Property.literal(value)

    enum = staticmethod(Property.enum)

    integer = staticmethod(Property.integer)
    instant = staticmethod(Property.instant)


def _registered(value: object) -> object:
    """A decorated property or enum class stands for its registration, as in `Field()`."""
    if isinstance(value, type) and issubclass(value, Enum):
        from dryv.author.modules.foundation.enum_registration import enum_reference

        return Property[object](enum_reference(value).ref)
    if isinstance(value, type) and issubclass(value, Property):
        from dryv.author.modules.foundation.families import family_reference

        base = family_reference(value)
        return Property[object](base.ref, base._shape)
    return value
