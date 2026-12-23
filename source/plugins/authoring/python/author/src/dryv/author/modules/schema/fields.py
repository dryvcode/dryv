"""Typed fields authoring contracts and construction."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import copy
from dataclasses import dataclass, replace
from enum import Enum
from functools import partial
from inspect import isfunction, ismethod
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Generic,
    Literal,
    Protocol,
    Self,
    TypeVar,
    cast,
    overload,
)

from dryv.author.contracts import (
    CanonicalValue,
    FieldArrayState,
    ProjectionUsageState,
    SchemaFieldRefState,
)
from dryv.author.contracts.foundation.vocabulary import (
    Filter,
    FilterSet,
    SchemaRole,
    Selection,
    require_choice,
)
from dryv.author.modules.composition.composition import FeatureDeclaration
from dryv.author.modules.composition.registration import SourceGroup
from dryv.author.modules.foundation.core import AuthoringError, Ref, SchemaRef
from dryv.author.modules.schema.capabilities import FieldFind, FieldPolicy, FieldTemplate
from dryv.author.modules.schema.schemas import (
    FieldSpec,
    Projection,
    SchemaDeclaration,
    schema_from_query,
)
from dryv.author.modules.schema.schemas import dynamic as _dynamic
from dryv.author.modules.schema.schemas import field as _field
from dryv.author.modules.schema.schemas import geometry as _geometry
from dryv.author.modules.schema.schemas import schema as schema_declaration
from dryv.author.modules.schema.schemas import unknown as _unknown

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Calculation, Computation, Policy
    from dryv.author.modules.foundation.contexts import Context
    from dryv.author.modules.persistence.storage import Relation, SchemaFacets
    from dryv.author.modules.schema.invariants import Invariant
    from dryv.author.modules.schema.sources import Source

from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.contracts.schema.geometry import GeometryAxes, GeometryKind, GeometryValue
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property
from dryv.author.modules.foundation.values import (
    E,
    Element,
    Projected,
    S,
    T,
    canonical_literal,
)
from dryv.author.modules.schema.query import (
    ArrayFilter,
    EnumFilter,
    NumberFilter,
    TextFilter,
    UsageFilter,
    ValueFilter,
)

MAX_SCHEMA_INHERITANCE_DEPTH = 64

# Class words that may name a field written earlier in the class: `soft_delete = archived_at`.
SCHEMA_FIELD_WORDS = frozenset({"owner", "soft_delete"})


class FieldInspection(FieldSpec):
    @staticmethod
    def fresh(value: FieldSpec) -> FieldSpec:
        result = copy(value)
        result._explanations = list(value._explanations)
        return result

    @staticmethod
    def filter_input(value: FieldSpec) -> FieldSpec:
        """The field as one filter value a caller sends: its type and secrecy, nothing else."""
        result = FieldInspection.fresh(value)
        result._description = None
        result._renamed_from = None
        result._default = None
        result._has_default = False
        result._generated = None
        result._mutation = None
        result._find = None
        result._cursor = False
        result._filename = False
        result._mediatype = False
        result._hidden = False
        result._copied_from = None
        result._policy = None
        result._relation = None
        result._related = None
        result._deferred_relation = None
        result._sources = None
        result._tags = ()
        result._roles = ()
        result._explanations = []
        return result

    @staticmethod
    def array_usage(value: FieldSpec) -> FieldArrayState | None:
        return value._array

    @staticmethod
    def nullable_usage(value: FieldSpec) -> bool:
        return value._nullable

    @staticmethod
    def optional_usage(value: FieldSpec) -> bool:
        return value._optional

    @staticmethod
    def role_words(value: FieldSpec) -> tuple[str, ...]:
        return value._roles

    @staticmethod
    def origin(value: FieldSpec) -> tuple[type, str] | None:
        return value._origin

    @staticmethod
    def find_filter(value: FieldSpec) -> bool:
        return value._find is not None and bool(value._find.filter)

    @staticmethod
    def find_operators(value: FieldSpec) -> tuple[str, ...]:
        """The filter operators a field allows; `ALL` expands to every one."""
        found = None if value._find is None else value._find.filter
        if found == "*":
            return tuple(item.value for item in Filter)
        return () if not found else tuple(str(item) for item in found)

    @staticmethod
    def mutation_role(value: FieldSpec) -> str | None:
        return value._mutation

    @staticmethod
    def generated_usage(value: FieldSpec) -> bool:
        return value._generated is not None

    @staticmethod
    def hidden_usage(value: FieldSpec) -> bool:
        return value._hidden

    @staticmethod
    def cursor_usage(value: FieldSpec) -> bool:
        return value._cursor

    @staticmethod
    def set_sources(spec: FieldSpec, values: tuple[SchemaFieldRefState, ...]) -> None:
        spec._expression_sources = values

    @staticmethod
    def expression_sources(spec: FieldSpec) -> tuple[SchemaFieldRefState, ...]:
        return spec._expression_sources

    @staticmethod
    def has_default(value: FieldSpec) -> bool:
        return value._has_default


class _SchemaType(type):
    def facets(cls) -> SchemaFacets:
        """Default for a schema that declares neither storage nor a facets method."""
        from dryv.author.modules.persistence.storage import SchemaFacets

        return SchemaFacets()


class Schema(metaclass=_SchemaType):
    """A declaration, never a record instance. Subclassing maps to canonical extends."""

    registration: ClassVar[Registration | None] = None
    __dryv_abstract__: ClassVar[bool] = False

    def __init_subclass__(cls, abstract: bool = False, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.__dryv_abstract__ = abstract

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return ()

    @classmethod
    def invariants(cls) -> tuple[Invariant, ...]:
        return ()

    def __new__(cls) -> Self:
        raise TypeError("Schema classes describe software; they are not runtime records")

    def __class_getitem__(cls, item: object) -> Any:
        """`Page[PublisherCard]`: the schema registered once for these arguments."""
        from dryv.author.modules.schema.generics import specialize

        return specialize(cls, item if isinstance(item, tuple) else (item,), None)

    @classmethod
    def specialize(cls, *arguments: object, name: str | None = None) -> Any:
        """`Page.specialize(SessionView, name="SessionPage")`: a public name for one specialization."""
        from dryv.author.modules.schema.generics import specialize

        return specialize(cls, arguments, name)


class Composite(Schema):
    """Structured value declaration; never registered as a canonical schema."""


class Input(Schema):
    """Author-only named field-port declaration, never a canonical schema."""


class FieldInfo(Protocol):
    name: str
    owner: type[Schema] | None
    spec: FieldSpec
    source: FieldInfo | None
    usage: ProjectionUsageState
    _shape: type[Schema] | ProjectionSchema | Callable[[], type[Schema] | ProjectionSchema] | None

    def reference(self) -> SchemaFieldRefState: ...


def field_shape(
    field: FieldInfo, *, optional: bool = False
) -> type[Schema] | ProjectionSchema | None:
    if (
        (FieldInspection.optional_usage(field.spec) and not optional)
        or FieldInspection.nullable_usage(field.spec)
        or FieldInspection.array_usage(field.spec) is not None
    ):
        return None
    shape = field._shape
    return (
        shape if isinstance(shape, (type, ProjectionSchema)) else None if shape is None else shape()
    )


def _field_value_message(value: object) -> str:
    return (
        f"Field() takes a registered property or a Schema class, not {type(value).__name__}; "
        "register the property first: Name = feature.property('name', dryv.Property.string()), "
        "then dryv.Field(Name)"
    )


def _deferred_schema(value: object) -> type[Schema] | ProjectionSchema:
    if not isinstance(value, (type, ProjectionSchema)):
        raise AuthoringError(_field_value_message(value))
    return cast("type[Schema] | ProjectionSchema", value)


_N = TypeVar("_N")


class Field(Generic[T]):
    @overload
    def __init__(
        self,
        value: Property[T] | type[Property[T]],
        *,
        optional: bool = False,
        nullable: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Field[_N | None],
        value: Property[_N] | type[Property[_N]],
        *,
        optional: bool = False,
        nullable: Literal[True],
    ) -> None:
        """`Field(Name, nullable=True)` is typed `Field[Name | None]`, like `.nullable()`."""

    @overload
    def __init__(
        self: Field[E],
        value: type[E],
        *,
        optional: bool = False,
        nullable: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Field[E | None], value: type[E], *, optional: bool = False, nullable: Literal[True]
    ) -> None: ...

    @overload
    def __init__(
        self: Field[S],
        value: type[S] | Callable[[], type[S]],
        *,
        optional: bool = False,
        nullable: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Field[S | None],
        value: type[S] | Callable[[], type[S]],
        *,
        optional: bool = False,
        nullable: Literal[True],
    ) -> None: ...

    @overload
    def __init__(
        self: Field[Any],
        value: TypeVar,
        *,
        optional: bool = False,
        nullable: bool = False,
    ) -> None:
        """A type parameter of a generic schema: `class Page[Item](Paged): items = Field(Item)`."""

    @overload
    def __init__(
        self: Field[Schema],
        value: ProjectionSchema | Callable[[], ProjectionSchema],
        *,
        optional: bool = False,
        nullable: bool = False,
    ) -> None: ...

    @overload
    def __init__(
        self: Field[str],
        value: type[object],
        *,
        optional: bool = False,
        nullable: bool = False,
    ) -> None:
        """A class registered with `Property.enum()`; the checker sees only a plain class."""

    def __init__(
        self,
        value: object,
        *,
        optional: bool = False,
        nullable: bool = False,
        **unsupported: object,
    ) -> None:
        if unsupported:
            raise AuthoringError(
                f"Field() has no {', '.join(map(repr, unsupported))} argument; "
                "use modifiers, for example dryv.Field(Name).optional()"
            )
        if not isinstance(value, (type, Property, ProjectionSchema, TypeVar)) and not (
            isfunction(value) or ismethod(value) or isinstance(value, partial)
        ):
            raise AuthoringError(_field_value_message(value))
        if isinstance(value, type) and issubclass(value, Schema):
            from dryv.author.modules.schema.generics import is_generic

            if is_generic(value):
                raise AuthoringError(
                    f"{value.__name__} is generic; use a specialization such as "
                    f"{value.__name__}[Item], not the template"
                )
        if isinstance(value, type) and issubclass(value, Enum):
            from dryv.author.modules.foundation.enum_registration import enum_reference

            reference = enum_reference(value)
            value = Property[T](reference.ref)
        if isinstance(value, type) and issubclass(value, Property):
            from dryv.author.modules.foundation.families import family_reference

            family_base = family_reference(value)
            value = Property[T](family_base.ref, family_base._shape)
        if isinstance(value, TypeVar):
            from dryv.author.modules.schema.generics import UnboundParameter

            self.spec = _field(UnboundParameter(value))
        elif isinstance(value, Property):
            self.spec = _field(value.ref)
        elif isinstance(value, (type, ProjectionSchema)):
            self.spec = _field(lambda: schema_ref(cast(type[Schema] | ProjectionSchema, value)))
        else:
            self.spec = _field(lambda: schema_ref(_deferred_schema(value())))
        self._shape: (
            type[Schema] | ProjectionSchema | Callable[[], type[Schema] | ProjectionSchema] | None
        ) = (
            value._shape
            if isinstance(value, Property)
            else None
            if isinstance(value, TypeVar)
            else cast(
                type[Schema] | ProjectionSchema | Callable[[], type[Schema] | ProjectionSchema],
                value,
            )
        )
        self.name = ""
        self.owner: type[Schema] | None = None
        self.source: FieldInfo | None = None
        self.usage = ProjectionUsageState()
        if optional:
            self.spec = FieldInspection.fresh(self.spec).optional()
        if nullable:
            self.spec = FieldInspection.fresh(self.spec).nullable()

    @staticmethod
    def unknown() -> Field[object]:
        return Field[object]._from_spec(_field(_unknown()))

    @staticmethod
    def dynamic() -> Field[object]:
        return Field[object]._from_spec(_field(_dynamic()))

    @staticmethod
    def geometry(
        *,
        shape: GeometryKind,
        srid: int,
        axes: GeometryAxes = GeometryAxes.XY,
        geography: bool = False,
    ) -> Field[GeometryValue]:
        require_choice(shape, GeometryKind)
        require_choice(axes, GeometryAxes)
        return Field[GeometryValue]._from_spec(
            _field(
                _geometry(
                    shape=shape.value,
                    srid=srid,
                    dimensions=axes.value,
                    geography=geography,
                )
            )
        )

    @staticmethod
    def template() -> FieldTemplate:
        """Common modifiers recorded once; call the result with a property: `title(Name)`."""
        return FieldTemplate()

    @staticmethod
    def selected(schema: type[Schema], source: Field[Projected]) -> Field[Projected]:
        """Refer to a projected field by its typed source, including after a rename."""
        matches = [
            field
            for field in fields_of(schema).values()
            if field.source is not None
            and field.source.owner is source.owner
            and field.source.name == source.name
        ]
        if len(matches) != 1 or (
            FieldInspection.array_usage(matches[0].spec) != FieldInspection.array_usage(source.spec)
            or FieldInspection.nullable_usage(matches[0].spec)
            != FieldInspection.nullable_usage(source.spec)
        ):
            raise AuthoringError(
                f"{schema.__name__} needs one matching projection of {source.name!r}"
            )
        return cast("Field[Projected]", matches[0])

    @staticmethod
    def project(
        value: Field[Projected], *, optional: bool | None = None, nullable: bool | None = None
    ) -> Field[Projected]:
        """Select a source field without inventing a new property or losing its value type.

        An omitted `optional` or `nullable` inherits the source; `True` sets it and `False`
        resets it on this copy only.
        """
        projected = copy(value)
        projected.spec = FieldInspection.fresh(value.spec)
        if optional is not None:
            projected.spec._optional = optional
        if nullable is not None:
            projected.spec._nullable = nullable
        if optional is not None or nullable is not None:
            projected.usage = replace(value.usage, optional=optional, nullable=nullable)
        projected.name = ""
        projected.owner = None
        projected.source = value
        return projected

    @classmethod
    def _from_spec(
        cls,
        spec: FieldSpec,
        *,
        source: FieldInfo | None = None,
        shape: type[Schema]
        | ProjectionSchema
        | Callable[[], type[Schema] | ProjectionSchema]
        | None = None,
    ) -> Field[T]:
        value = object.__new__(cls)
        value.spec = spec
        value._shape = shape
        value.name = ""
        value.owner = None
        value.source = source
        value.usage = ProjectionUsageState()
        return value

    def __set_name__(self, owner: type[Schema], name: str) -> None:
        if name in SCHEMA_FIELD_WORDS and self.owner is not None and issubclass(owner, self.owner):
            # `owner = organization_id` points a class word at a field already written.
            return
        if self.owner is not None:
            raise AuthoringError("A field descriptor cannot be reused; construct Field(...) again")
        self.owner = owner
        self.name = name
        self.spec._origin = (owner, name)

    def __get__(self, instance: object, owner: type[Schema]) -> Field[T]:
        if owner is self.owner:
            return self
        bound = Field[T]._from_spec(self.spec, source=self.source, shape=self._shape)
        bound.name = self.name
        bound.owner = owner
        bound.usage = self.usage
        return bound

    def reference(self) -> SchemaFieldRefState:
        if self.owner is None:
            raise AuthoringError("A field must belong to a registered schema")
        return schema_ref(self.owner).field(self.name)

    def require_modifiable(self) -> None:
        if self.source is not None:
            raise AuthoringError("Projected fields cannot be modified; configure the source schema")

    @overload
    def default(self: Field[S], value: Mapping[str, CanonicalValue]) -> Field[T]: ...

    @overload
    def default(self: Field[S | None], value: Mapping[str, CanonicalValue] | None) -> Field[T]: ...

    @overload
    def default(
        self: Field[list[S]], value: Sequence[Mapping[str, CanonicalValue]]
    ) -> Field[T]: ...

    @overload
    def default(
        self: Field[list[S] | None], value: Sequence[Mapping[str, CanonicalValue]] | None
    ) -> Field[T]: ...

    @overload
    def default(self, value: T | Calculation[T]) -> Field[T]: ...

    def default(
        self,
        value: T
        | Calculation[T]
        | Mapping[str, CanonicalValue]
        | Sequence[Mapping[str, CanonicalValue]]
        | None,
    ) -> Field[T]:
        from dryv.author.modules.behavior.handles import Calculation

        self.require_modifiable()
        default: Ref | CanonicalValue
        if isinstance(value, Calculation):
            default = value.ref
        else:
            literal: object = value
            if isinstance(value, Mapping):
                literal = dict(value)
            elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
                literal = list(value)
            default = canonical_literal(literal)
        spec = FieldInspection.fresh(self.spec).default(default)
        return Field[T]._from_spec(spec, source=self.source, shape=self._shape)

    def nullable(self) -> Field[T | None]:
        value = Field[T | None]._from_spec(
            FieldInspection.fresh(self.spec).nullable(), source=self.source, shape=self._shape
        )
        value.usage = replace(self.usage, nullable=True) if self.source is not None else self.usage
        return value

    def maybe(self) -> Field[T | None]:
        """Optional and nullable: the field may be left out and may be empty."""
        return self.optional().nullable()

    def optional(self) -> Field[T]:
        value = Field[T]._from_spec(
            FieldInspection.fresh(self.spec).optional(), source=self.source, shape=self._shape
        )
        value.usage = replace(self.usage, optional=True) if self.source is not None else self.usage
        return value

    def array(
        self: Field[Element],
        exact: int | None = None,
        *,
        min: int | None = None,
        max: int | None = None,
    ) -> Field[list[Element]]:
        if FieldInspection.array_usage(self.spec) is not None:
            raise AuthoringError("Field array usage cannot be nested; use a type expression")
        if FieldInspection.nullable_usage(self.spec):
            raise AuthoringError("Apply array() before nullable() to preserve whole-array typing")
        value = Field[list[Element]]._from_spec(
            FieldInspection.fresh(self.spec).array(exact, min=min, max=max),
            source=self.source,
            shape=self._shape,
        )
        value.usage = (
            replace(self.usage, array=FieldInspection.array_usage(value.spec))
            if self.source is not None
            else self.usage
        )
        return value

    def sources(self, **values: Source | Callable[[], Source]) -> Field[T]:
        from dryv.author.modules.schema.sources import Source, SourceAdapter

        self.require_modifiable()
        if any(not isinstance(value, Source) and not callable(value) for value in values.values()):
            raise AuthoringError("Field sources require authored Source declarations")
        spec = FieldInspection.fresh(self.spec).sources(
            {name: SourceAdapter(value) for name, value in values.items()}
        )
        return Field[T]._from_spec(spec, source=self.source, shape=self._shape)

    def defer(self, target: str, *, reason: str) -> Field[T]:
        self.require_modifiable()
        spec = FieldInspection.fresh(self.spec).deferred_relation(target, reason=reason)
        return Field[T]._from_spec(spec, source=self.source, shape=self._shape)

    def related(
        self,
        *,
        via: FieldInfo | Callable[[], FieldInfo],
        inverse: FieldInfo | Callable[[], FieldInfo] | None = None,
        cardinality: Literal["one-to-one", "one-to-many", "many-to-one", "many-to-many"]
        | None = None,
    ) -> Field[T]:
        self.require_modifiable()

        def reference(value: FieldInfo | Callable[[], FieldInfo]) -> SchemaFieldRefState:
            field = value() if callable(value) else value
            if not isinstance(field, Field):
                raise AuthoringError("A related-field reference must resolve to a field")
            return field.reference()

        spec = FieldInspection.fresh(self.spec).related(
            via=lambda: reference(via),
            inverse=None if inverse is None else lambda: reference(inverse),
            cardinality=cardinality,
        )
        return Field[T]._from_spec(spec, source=self.source, shape=self._shape)

    def generated(self, value: Computation[Context, T] | Calculation[T]) -> Field[T]:
        self.require_modifiable()
        spec = FieldInspection.fresh(self.spec).generated(value.ref)
        FieldInspection.set_sources(spec, tuple(field.reference() for field in value._sources))
        return Field[T]._from_spec(spec, source=self.source, shape=self._shape)

    def hidden(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).hidden(), source=self.source, shape=self._shape
        )

    def system(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).system(), source=self.source, shape=self._shape
        )

    @overload
    def find(self, rule: FieldFind, /) -> Field[T]: ...

    @overload
    def find(
        self: Field[str],
        /,
        *,
        filter: Sequence[TextFilter] | FilterSet | None = None,
        sort: bool = False,
        search: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[str | None],
        /,
        *,
        filter: Sequence[TextFilter] | FilterSet | None = None,
        sort: bool = False,
        search: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[str]],
        /,
        *,
        filter: Sequence[TextFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        search: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[str] | None],
        /,
        *,
        filter: Sequence[TextFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        search: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[int],
        /,
        *,
        filter: Sequence[NumberFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[int | None],
        /,
        *,
        filter: Sequence[NumberFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[int]],
        /,
        *,
        filter: Sequence[NumberFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[int] | None],
        /,
        *,
        filter: Sequence[NumberFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[float],
        /,
        *,
        filter: Sequence[NumberFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[float | None],
        /,
        *,
        filter: Sequence[NumberFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[float]],
        /,
        *,
        filter: Sequence[NumberFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[float] | None],
        /,
        *,
        filter: Sequence[NumberFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[bool],
        /,
        *,
        filter: Sequence[ValueFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[bool | None],
        /,
        *,
        filter: Sequence[ValueFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[bool]],
        /,
        *,
        filter: Sequence[ValueFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[bool] | None],
        /,
        *,
        filter: Sequence[ValueFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[E],
        /,
        *,
        filter: Sequence[EnumFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[E | None],
        /,
        *,
        filter: Sequence[EnumFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[E]],
        /,
        *,
        filter: Sequence[EnumFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[E] | None],
        /,
        *,
        filter: Sequence[EnumFilter | ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[Element]],
        /,
        *,
        filter: Sequence[ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self: Field[list[Element] | None],
        /,
        *,
        filter: Sequence[ArrayFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    @overload
    def find(
        self,
        /,
        *,
        filter: Sequence[UsageFilter] | FilterSet | None = None,
        sort: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]: ...

    def find(
        self,
        rule: FieldFind | None = None,
        /,
        *,
        filter: Sequence[Filter] | FilterSet | None = None,
        sort: bool = False,
        search: bool = False,
        allow_nested: bool = False,
        select: Selection | None = None,
    ) -> Field[T]:
        self.require_modifiable()
        if rule is not None:
            if not isinstance(rule, FieldFind):
                raise AuthoringError("find() takes a FieldFind rule, for example find(sort=True)")
            if filter is not None or sort or search or allow_nested or select is not None:
                raise AuthoringError("find(rule) takes no other options; call the rule instead")
            filter, sort, search = rule.filter, rule.sort, rule.search
            allow_nested, select = rule.allow_nested, rule.select
        selected = (
            filter.value
            if isinstance(filter, FilterSet)
            else None
            if filter is None
            else tuple(require_choice(item, Filter).value for item in filter)
        )
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).find(
                filter=selected,
                sort=sort,
                search=search,
                allow_nested=allow_nested,
                select=None if select is None else require_choice(select, Selection).value,
            ),
            source=self.source,
            shape=self._shape,
        )

    @overload
    def policy(self, rule: FieldPolicy, /) -> Field[T]: ...

    @overload
    def policy(
        self, /, *, read: Policy[Context] | None = None, write: Policy[Context] | None = None
    ) -> Field[T]: ...

    def policy(
        self,
        rule: FieldPolicy | None = None,
        /,
        *,
        read: Policy[Context] | None = None,
        write: Policy[Context] | None = None,
    ) -> Field[T]:
        self.require_modifiable()
        if rule is not None:
            if not isinstance(rule, FieldPolicy):
                raise AuthoringError("policy() takes a FieldPolicy, not a find rule or role")
            if read is not None or write is not None:
                raise AuthoringError("policy(rule) takes no other options")
            read, write = rule.read, rule.write
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).policy(
                read=None if read is None else read.ref, write=None if write is None else write.ref
            ),
            shape=self._shape,
        )

    def required(self) -> Field[T]:
        value = Field[T]._from_spec(
            FieldInspection.fresh(self.spec).required(), source=self.source, shape=self._shape
        )
        value.usage = replace(self.usage, optional=False) if self.source is not None else self.usage
        return value

    def fixed(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).fixed(), shape=self._shape)

    def context(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).context(), shape=self._shape)

    def transition(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).transition(), shape=self._shape)

    def renamed_from(self, value: str) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).renamed_from(value), shape=self._shape
        )

    def cursor(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).cursor(), shape=self._shape)

    def sensitive(self) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).sensitive(), shape=self._shape)

    def description(self, value: str) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).description(value), shape=self._shape
        )

    def notes(self, kind: KindChoice, text: str) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).notes(explanation_kind(kind), text),
            shape=self._shape,
        )

    def tags(self, *values: str) -> Field[T]:
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).tags(*values), shape=self._shape
        )

    def roles(self, *values: str) -> Field[T]:
        """Descriptive words for this field: `Field(Title).roles(FieldRole.TITLE)`."""
        self.require_modifiable()
        return Field[T]._from_spec(
            FieldInspection.fresh(self.spec).roles(*values), shape=self._shape
        )

    def filename(self) -> Field[T]:
        """The name the caller sees for the file this schema carries."""
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).filename(), shape=self._shape)

    def mediatype(self) -> Field[T]:
        """The content type of the file this schema carries."""
        self.require_modifiable()
        return Field[T]._from_spec(FieldInspection.fresh(self.spec).mediatype(), shape=self._shape)


@overload
def field(value: Property[T]) -> Field[T]: ...


@overload
def field(value: type[E]) -> Field[E]: ...


@overload
def field(value: type[S] | Callable[[], type[S]]) -> Field[S]: ...


@overload
def field(value: ProjectionSchema | Callable[[], ProjectionSchema]) -> Field[Schema]: ...


def field(
    value: Property[T]
    | type[E]
    | type[S]
    | ProjectionSchema
    | Callable[[], type[S]]
    | Callable[[], ProjectionSchema],
) -> Field[T] | Field[E] | Field[S] | Field[Schema]:
    return Field(value)


def project_field(value: Field[T]) -> Field[T]:
    return Field.project(value)


def local_fields(schema: type[Schema]) -> dict[str, FieldInfo]:
    return {
        name: item
        for name, item in vars(schema).items()
        if isinstance(item, Field) and item.name == name
    }


def fields_of(schema: type[Schema]) -> dict[str, FieldInfo]:
    """Every field in declared order, inherited ones first."""
    names = dict.fromkeys(name for base in reversed(schema.__mro__) for name in local_fields(base))
    return {name: cast(FieldInfo, getattr(schema, name)) for name in names}


@dataclass(frozen=True)
class Registration:
    group: SourceGroup
    raw: SchemaDeclaration


def declaration(schema: type[Schema]) -> SchemaDeclaration:
    registration = vars(schema).get("registration")
    if not isinstance(registration, Registration):
        from dryv.author.modules.schema.generics import is_generic

        if is_generic(schema):
            raise AuthoringError(
                f"{schema.__name__} is generic; use a specialization such as "
                f"{schema.__name__}[Item], not the template"
            )
        raise AuthoringError(f"Schema {schema.__name__} has not been registered")
    return registration.raw


@dataclass(frozen=True, init=False)
class ProjectionSchema:
    """Registered schema handle; builder selections do not invent Python members."""

    raw: SchemaDeclaration

    def __init__(self) -> None:
        raise TypeError("Register projection schemas through Group.projection")

    @classmethod
    def _of(cls, raw: SchemaDeclaration) -> Self:
        value = object.__new__(cls)
        object.__setattr__(value, "raw", raw)
        return value


def schema_ref(schema: type[Schema] | ProjectionSchema) -> SchemaRef:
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
    query: Ref | None = None,
    selection_path: tuple[str, ...] | Callable[[], tuple[str, ...]] = (),
    owner: FeatureDeclaration | None = None,
    role: SchemaRole | None = None,
    abstract: bool = False,
) -> type[S]:
    if role is not None:
        require_choice(role, SchemaRole)
    if isinstance(vars(schema).get("registration"), Registration):
        raise AuthoringError(f"Schema {schema.__name__} is already registered")
    if len(schema.__bases__) != 1 or not issubclass(schema.__bases__[0], Schema):
        raise AuthoringError("Schema inheritance requires one Schema parent")
    depth = sum(1 for base in schema.__mro__ if base is not Schema and issubclass(base, Schema))
    if depth > MAX_SCHEMA_INHERITANCE_DEPTH:
        raise AuthoringError(
            f"Schema inheritance exceeds {MAX_SCHEMA_INHERITANCE_DEPTH} authored levels"
        )
    parent = schema.__bases__[0]
    if parent is not Schema:
        declaration(parent)
        overlap = set(fields_of(parent)) & set(vars(schema))
        if overlap:
            raise AuthoringError(f"Inherited fields cannot be redefined: {sorted(overlap)}")
    fields = local_fields(schema)
    if set(fields) & {"facets", "relations", "registration", "invariants"}:
        raise AuthoringError(
            "Field names cannot replace reserved schema methods: facets, relations, registration, invariants"
        )
    if query is not None and (fields or parent is not Schema or projection is not None):
        raise AuthoringError(
            "Query-derived schemas require a direct Schema class without authored fields or projection"
        )
    if not fields and parent is Schema and not abstract and query is None:
        raise AuthoringError("A schema class must declare fields")
    raw: SchemaDeclaration
    if query is not None:
        if callable(selection_path):
            from dryv.author.modules.schema.query_result import QueryResultSchema

            raw = QueryResultSchema(query, selection_path)
        else:
            raw = schema_from_query(query, *selection_path)
    else:
        raw = schema_declaration(
            {
                name: item.spec
                if item.source is None
                else item.spec.copied_from(item.source.reference)
                for name, item in fields.items()
            }
            if projection is None
            else {}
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
