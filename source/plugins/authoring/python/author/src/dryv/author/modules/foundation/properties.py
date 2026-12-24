"""Reusable value meaning: the ``prop`` namespace and type-expression helpers."""

from __future__ import annotations

import inspect
import re
from collections.abc import Callable, Iterator, Mapping
from typing import TYPE_CHECKING, Literal, TypeAlias, TypedDict, Unpack, get_args

from dryv.author.contracts import (
    PROPERTY_KINDS,
    ArrayTypeState,
    BooleanPropertyState,
    CanonicalScalar,
    CanonicalValue,
    CompositePropertyState,
    DeclarationKind,
    DeclRef,
    DeprecationState,
    EnumMemberState,
    EnumPropertyState,
    FieldArrayState,
    FilePropertyState,
    GenericApplicationState,
    GenericDefinitionState,
    JsonPropertyState,
    LengthState,
    LiteralPropertyState,
    NoteState,
    NullableTypeState,
    NumberPropertyState,
    ObjectTypeState,
    ParameterTypeState,
    PatternState,
    PropertyState,
    RangeState,
    RecordPropertyState,
    ReferenceTypeState,
    StringFormat,
    StringPropertyState,
    TemporalDurationState,
    TemporalPropertyState,
    TemporalRangeState,
    TupleTypeState,
    TypeExpressionState,
    TypeParameterState,
    UnionPropertyState,
)
from dryv.author.contracts.foundation.normalization import StringNormalizationState
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    Ref,
    as_decl_ref,
    require_text,
)

if TYPE_CHECKING:
    from dryv.author.modules.schema.schemas import FieldSpec

VALUE_KINDS = frozenset({*PROPERTY_KINDS, "schema"})


class TypeParameter:
    """A named generic type parameter, e.g. ``T`` in ``Page<T>``."""

    def __init__(self, name: str, description: str | None = None) -> None:
        self.name = require_text(name, "type parameter name")
        self.description = description

    def to_state(self) -> TypeParameterState:
        return TypeParameterState(name=self.name, description=self.description)

    def type_state(self) -> ParameterTypeState:
        return ParameterTypeState(self.name)


PropertyInput = Ref | Declaration | TypeParameter


def input_expression(value: PropertyInput) -> TypeExpressionState:
    if isinstance(value, TypeParameter):
        return value.type_state()
    return ReferenceTypeState(as_decl_ref(value, VALUE_KINDS, "type reference"))


def length_state(exact: int | None, min: int | None, max: int | None) -> LengthState:
    if exact is not None:
        if min is not None or max is not None:
            raise AuthoringError("length exact cannot be combined with min/max")
        return LengthState(exact=_non_negative(exact, "length exact"))
    if min is None and max is None:
        raise AuthoringError("length requires exact or at least one of min/max")
    if min is not None and max is not None and min > max:
        raise AuthoringError("length min must not exceed max")
    return LengthState(
        min=None if min is None else _non_negative(min, "length min"),
        max=None if max is None else _non_negative(max, "length max"),
    )


def array_state(exact: int | None, min: int | None, max: int | None) -> FieldArrayState:
    if exact is not None:
        value = _non_negative(exact, "array exact length")
        return FieldArrayState(min=value, max=value)
    if min is not None and max is not None and min > max:
        raise AuthoringError("array min length must not exceed max")
    return FieldArrayState(
        min=None if min is None else _non_negative(min, "array min length"),
        max=None if max is None else _non_negative(max, "array max length"),
    )


def _non_negative(value: int, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise AuthoringError(f"{field} must be a non-negative integer")
    return value


# --------------------------------------------------------------------------------------
# Property declarations
# --------------------------------------------------------------------------------------


class PropertyMetadata(TypedDict):
    group: DeclRef | None
    feature: DeclRef | None
    description: str | None
    examples: tuple[CanonicalValue, ...]
    deprecated: DeprecationState | None
    removed: bool
    tags: tuple[str, ...] | None
    roles: tuple[str, ...] | None
    notes: tuple[NoteState, ...] | None


class PropertyDeclaration(Declaration, MetadataMixin):
    """Common description/examples/lifecycle for every reusable property."""

    def __init__(self, kind: DeclarationKind) -> None:
        super().__init__(kind)
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._description: str | None = None
        self._examples: tuple[CanonicalValue, ...] = ()
        self._deprecated: DeprecationState | None = None
        self._removed = False

    def description(self, value: str) -> PropertyDeclaration:
        self._description = require_text(value, "property description")
        return self

    def examples(self, *values: CanonicalValue) -> PropertyDeclaration:
        self._examples = tuple(values)
        return self

    def deprecated(
        self, *, since: str, reason: str, replaced_by: Ref | None = None
    ) -> PropertyDeclaration:
        self._deprecated = DeprecationState(
            since=require_text(since, "deprecation since"),
            reason=require_text(reason, "deprecation reason"),
            replaced_by=None
            if replaced_by is None
            else as_decl_ref(replaced_by, PROPERTY_KINDS, "replaced_by"),
        )
        return self

    def removed(
        self, *, since: str, reason: str, replaced_by: Ref | None = None
    ) -> PropertyDeclaration:
        self.deprecated(since=since, reason=reason, replaced_by=replaced_by)
        self._removed = True
        return self

    def _base(self) -> PropertyMetadata:
        return {
            "group": self._owner_group(),
            "feature": self._owner_feature(),
            "description": self._description,
            "examples": self._examples,
            "deprecated": self._deprecated,
            "removed": self._removed,
            "tags": self._metadata_tags(),
            "roles": self._metadata_roles(),
            "notes": self._metadata_explanations(),
        }

    def inline_type(self) -> TypeExpressionState:
        """Type expression used when this declaration is a generic body."""

        return ReferenceTypeState(self.ref())

    def to_state(self) -> PropertyState:
        raise NotImplementedError


class StringProperty(PropertyDeclaration):
    def __init__(self, kind: Literal["text", "format"], format: StringFormat | None = None) -> None:
        super().__init__("primitive")
        if format is not None and format not in get_args(StringFormat):
            raise AuthoringError(
                f"unknown string format {format!r}; use text with a pattern instead"
            )
        self._kind: Literal["text", "format"] = kind
        self._format: StringFormat | None = format
        self._length: LengthState | None = None
        self._pattern: PatternState | None = None
        self._normalization: StringNormalizationState | None = None

    def length(
        self, exact: int | None = None, *, min: int | None = None, max: int | None = None
    ) -> StringProperty:
        self._length = length_state(exact, min, max)
        return self

    def pattern(
        self,
        *,
        match: tuple[str, ...] | list[str] | None = None,
        starts: tuple[str, ...] | list[str] | None = None,
        ends: tuple[str, ...] | list[str] | None = None,
        allow: tuple[str, ...] | list[str] | None = None,
        deny: tuple[str, ...] | list[str] | None = None,
    ) -> StringProperty:
        def normalize(
            name: str, values: tuple[str, ...] | list[str] | None
        ) -> tuple[str, ...] | None:
            if values is None:
                return None
            # A space or line break is a real entry, as the Engine's contract says.
            items = list(values)
            if any(not isinstance(item, str) or item == "" for item in items):
                raise AuthoringError(f"pattern {name} entries must be non-empty text")
            if not items:
                raise AuthoringError(f"pattern {name} must not be empty")
            if len(set(items)) != len(items):
                raise AuthoringError(f"pattern {name} entries must be unique")
            return tuple(sorted(items))

        state = PatternState(
            match=normalize("match", match),
            starts=normalize("starts", starts),
            ends=normalize("ends", ends),
            allow=normalize("allow", allow),
            deny=normalize("deny", deny),
        )
        if state == PatternState():
            raise AuthoringError("pattern requires at least one matching constraint")
        self._pattern = state
        return self

    def to_state(self) -> StringPropertyState:
        return StringPropertyState(
            kind=self._kind,
            format=self._format,
            length=self._length,
            pattern=self._pattern,
            normalization=self._normalization,
            **self._base(),
        )


NumberKind = Literal["number", "integer", "decimal", "float", "double"]


class NumberProperty(PropertyDeclaration):
    def __init__(
        self,
        kind: NumberKind = "number",
        *,
        format: str | None = None,
        range: RangeState | None = None,
        multiple_of: int | float | None = None,
        bits: int | None = None,
        unsigned: bool | None = None,
        precision: int | None = None,
        scale: int | None = None,
        currency: str | None = None,
        minor_units: bool = False,
    ) -> None:
        super().__init__("primitive")
        if (currency is not None or minor_units) and format != "money":
            raise AuthoringError("currency and minor_units are only valid for money properties")
        if format == "money":
            if minor_units and kind != "integer":
                raise AuthoringError("money in minor units must be an integer")
            if not minor_units and kind != "decimal":
                raise AuthoringError("money in major units must be a decimal")
        if currency is not None and not re.fullmatch(r"[A-Z]{3}", currency):
            raise AuthoringError("currency must be an ISO 4217 code such as KES")
        self._currency = currency
        self._minor_units: Literal[True] | None = True if minor_units else None
        self._kind: NumberKind = kind
        self._format = format
        self._range = range
        self._multiple_of = multiple_of
        self._bits = bits
        self._unsigned = unsigned
        self._precision: int | None = precision
        self._scale = scale

    def format(self, value: str) -> NumberProperty:
        selected = require_text(value, "numeric format")
        if selected == "money":
            if self._minor_units and self._kind != "integer":
                raise AuthoringError("money in minor units must be an integer")
            if not self._minor_units and self._kind != "decimal":
                raise AuthoringError("money in major units must be a decimal")
        elif self._currency is not None or self._minor_units:
            raise AuthoringError("currency and minor units require money format")
        self._format = selected
        return self

    def range(
        self, *, min: int | float | None = None, max: int | float | None = None
    ) -> NumberProperty:
        self._range = range_state(min, max)
        return self

    def between(self, min: int | float, max: int | float) -> NumberProperty:
        return self.range(min=min, max=max)

    def at_least(self, min: int | float) -> NumberProperty:
        return self.range(min=min, max=None if self._range is None else self._range.max)

    def at_most(self, max: int | float) -> NumberProperty:
        return self.range(min=None if self._range is None else self._range.min, max=max)

    def multiple_of(self, value: int | float) -> NumberProperty:
        if value <= 0:
            raise AuthoringError("multiple_of must be positive")
        self._multiple_of = value
        return self

    def to_state(self) -> NumberPropertyState:
        return NumberPropertyState(
            kind=self._kind,
            format=self._format,
            range=self._range,
            multiple_of=self._multiple_of,
            bits=self._bits,
            unsigned=self._unsigned,
            precision=self._precision,
            scale=self._scale,
            currency=self._currency,
            minor_units=self._minor_units,
            **self._base(),
        )


def range_state(min: int | float | None, max: int | float | None) -> RangeState:
    if min is None and max is None:
        raise AuthoringError("range requires at least one of min/max")
    if min is not None and max is not None and min > max:
        raise AuthoringError("range min must not exceed max")
    return RangeState(min=min, max=max)


class BooleanProperty(PropertyDeclaration):
    def __init__(self) -> None:
        super().__init__("primitive")

    def to_state(self) -> BooleanPropertyState:
        return BooleanPropertyState(**self._base())


class FileProperty(PropertyDeclaration):
    def __init__(self, media_types: tuple[str, ...], max_bytes: int | None) -> None:
        super().__init__("primitive")
        if not media_types:
            raise AuthoringError("A file property names the media types it accepts")
        self._media_types = media_types
        self._max_bytes = max_bytes

    def limit(self, max_bytes: int) -> None:
        self._max_bytes = max_bytes

    def to_state(self) -> FilePropertyState:
        return FilePropertyState(
            media_types=self._media_types, max_bytes=self._max_bytes, **self._base()
        )


class JsonProperty(PropertyDeclaration):
    def __init__(self, document: Ref | None) -> None:
        super().__init__("primitive")
        self._document = (
            None if document is None else as_decl_ref(document, frozenset({"schema"}), "document")
        )

    def to_state(self) -> JsonPropertyState:
        return JsonPropertyState(document=self._document, **self._base())


TemporalPrecision = Literal["second", "millisecond", "microsecond"]
TemporalBound: TypeAlias = str | Ref | None


class TemporalOptions(TypedDict, total=False):
    precision: TemporalPrecision | None
    range: tuple[TemporalBound, TemporalBound] | None
    past: Literal[True] | TemporalDurationState | None
    future: Literal[True] | TemporalDurationState | None
    time_zone: str | None


class TemporalProperty(PropertyDeclaration):
    def __init__(
        self,
        kind: str,
        *,
        point: Ref | None = None,
        precision: TemporalPrecision | None = None,
        range: tuple[TemporalBound, TemporalBound] | None = None,
        past: Literal[True] | TemporalDurationState | None = None,
        future: Literal[True] | TemporalDurationState | None = None,
        time_zone: str | None = None,
    ) -> None:
        super().__init__("temporal")
        self._kind = kind
        self._point = (
            None if point is None else as_decl_ref(point, frozenset({"temporal"}), "point")
        )
        self._precision: TemporalPrecision | None = precision
        self._range: TemporalRangeState | None = None
        self._past: Literal[True] | TemporalDurationState | None = past
        self._future: Literal[True] | TemporalDurationState | None = future
        self._time_zone = time_zone
        if range is not None:
            self.range(min=range[0], max=range[1])

    def precision(self, value: TemporalPrecision) -> TemporalProperty:
        self._precision = value
        return self

    def range(self, *, min: TemporalBound = None, max: TemporalBound = None) -> TemporalProperty:
        if min is None and max is None:
            raise AuthoringError("temporal range requires min or max")
        self._range = TemporalRangeState(min=_bound(min), max=_bound(max))
        return self

    def past(self, value: Literal[True] | TemporalDurationState = True) -> TemporalProperty:
        self._past = value
        return self

    def future(self, value: Literal[True] | TemporalDurationState = True) -> TemporalProperty:
        self._future = value
        return self

    def time_zone(self, value: str) -> TemporalProperty:
        self._time_zone = require_text(value, "time zone")
        return self

    def to_state(self) -> TemporalPropertyState:
        if self._kind in {"instant", "zoned-date-time"}:
            if self._precision is None:
                raise AuthoringError(f"{self._kind} temporal properties require precision")
        elif self._precision is not None:
            raise AuthoringError(f"precision is not valid for temporal kind {self._kind!r}")
        return TemporalPropertyState(
            kind=self._kind,
            precision=self._precision,
            point=self._point,
            range=self._range,
            past=self._past,
            future=self._future,
            time_zone=self._time_zone,
            **self._base(),
        )


def _bound(value: TemporalBound) -> str | DeclRef | None:
    if isinstance(value, Ref):
        return as_decl_ref(value, frozenset({"expression"}), "temporal bound")
    return value


EnumInput: TypeAlias = (
    "Mapping[str, CanonicalScalar | EnumMemberState] | list[str] | tuple[str, ...]"
)


class EnumProperty(PropertyDeclaration):
    def __init__(self, values: EnumInput) -> None:
        super().__init__("enum")
        if not values:
            raise AuthoringError("enum requires at least one member")
        self._values: dict[str, EnumMemberState] = {}
        entries = values.items() if isinstance(values, Mapping) else self._list_members(values)
        for name, member in entries:
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise AuthoringError(f"invalid enum member key {name!r}: expected an identifier")
            if name in self._values:
                raise AuthoringError(f"duplicate enum member {name!r}")
            self._values[name] = (
                member if isinstance(member, EnumMemberState) else EnumMemberState(value=member)
            )
        self._ordered = False

    @staticmethod
    def _list_members(values: list[str] | tuple[str, ...]) -> Iterator[tuple[str, str]]:
        for value in values:
            if not isinstance(value, str):
                raise AuthoringError("enum list members must be strings")
            yield re.sub(r"([A-Za-z0-9])-(?=[A-Za-z0-9])", r"\1_", value), value

    def ordered(self, value: bool = True) -> EnumProperty:
        self._ordered = value
        return self

    def to_state(self) -> EnumPropertyState:
        return EnumPropertyState(
            values=dict(self._values),
            ordered=True if self._ordered else None,
            **self._base(),
        )


def enum_member(
    value: CanonicalScalar, *, title: str | None = None, description: str | None = None
) -> EnumMemberState:
    return EnumMemberState(value=value, title=title, description=description)


class CompositeProperty(PropertyDeclaration):
    def __init__(self, fields: Mapping[str, FieldSpec]) -> None:
        super().__init__("composite")
        if not fields:
            raise AuthoringError("composite requires at least one field")
        self._fields = dict(fields)
        self._invariants: tuple[DeclRef, ...] = ()

    def invariants(self, *values: Ref) -> CompositeProperty:
        self._invariants = tuple(
            as_decl_ref(value, frozenset({"expression"}), "invariant") for value in values
        )
        return self

    def inline_type(self) -> TypeExpressionState:
        fields = {name: spec.inline_type() for name, spec in sorted(self._fields.items())}
        required = tuple(
            name for name, spec in sorted(self._fields.items()) if not spec.is_optional()
        )
        return ObjectTypeState(fields=fields, required=required)

    def to_state(self) -> CompositePropertyState:
        return CompositePropertyState(
            fields={name: spec.composite_state() for name, spec in sorted(self._fields.items())},
            invariants=self._invariants,
            **self._base(),
        )


class LiteralProperty(PropertyDeclaration):
    def __init__(self, value: CanonicalScalar | None) -> None:
        super().__init__("literal")
        self._value = value

    def inline_type(self) -> TypeExpressionState:
        from dryv.author.contracts import LiteralTypeState

        return LiteralTypeState(self._value)

    def to_state(self) -> LiteralPropertyState:
        return LiteralPropertyState(value=self._value, **self._base())


class UnionProperty(PropertyDeclaration):
    def __init__(
        self,
        discriminant: str,
        members: Mapping[str, PropertyInput],
        *,
        representation: Literal["adjacent", "internal"] | None = None,
    ) -> None:
        super().__init__("union")
        if len(members) < 2:
            raise AuthoringError("union requires at least two members")
        self._representation: Literal["adjacent", "internal"] | None = representation
        self._discriminant = require_text(discriminant, "union discriminant")
        self._members = {name: input_expression(value) for name, value in sorted(members.items())}

    def inline_type(self) -> TypeExpressionState:
        from dryv.author.contracts import UnionTypeState

        return UnionTypeState(tuple(self._members.values()))

    def to_state(self) -> UnionPropertyState:
        return UnionPropertyState(
            discriminant=self._discriminant,
            representation=self._representation,
            members=dict(self._members),
            **self._base(),
        )


class RecordProperty(PropertyDeclaration):
    def __init__(self, keys: PropertyInput, values: PropertyInput) -> None:
        super().__init__("record")
        self._keys = input_expression(keys)
        self._values = input_expression(values)

    def inline_type(self) -> TypeExpressionState:
        from dryv.author.contracts import RecordTypeState

        return RecordTypeState(self._keys, self._values)

    def to_state(self) -> RecordPropertyState:
        return RecordPropertyState(keys=self._keys, values=self._values, **self._base())


class TupleProperty(PropertyDeclaration):
    def __init__(self, items: tuple[PropertyInput, ...]) -> None:
        super().__init__("tuple")
        if not items:
            raise AuthoringError("tuple requires at least one item")
        self._items = tuple(input_expression(item) for item in items)

    def inline_type(self) -> TypeExpressionState:
        return TupleTypeState(self._items)

    def to_state(self) -> PropertyState:
        from dryv.author.contracts import TuplePropertyState

        return TuplePropertyState(items=self._items, **self._base())


_GENERIC_NAMES = ("T", "X", "Y", "Z", "A", "B", "C", "D")


class GenericDefinitionProperty(PropertyDeclaration):
    def __init__(self, parameters: tuple[TypeParameter, ...], body: TypeExpressionState) -> None:
        super().__init__("generic")
        self._parameters = parameters
        self._body = body

    def to_state(self) -> GenericDefinitionState:
        return GenericDefinitionState(
            parameters=tuple(parameter.to_state() for parameter in self._parameters),
            value=self._body,
            **self._base(),
        )


class GenericApplicationProperty(PropertyDeclaration):
    def __init__(self, target: Ref, arguments: tuple[PropertyInput, ...]) -> None:
        super().__init__("generic")
        self._target = as_decl_ref(target, frozenset({"generic"}), "generic target")
        self._arguments = tuple(input_expression(value) for value in arguments)

    def to_state(self) -> GenericApplicationState:
        return GenericApplicationState(
            ref=self._target,
            arguments=self._arguments,
            **self._base(),
        )


def _body_expression(value: object) -> TypeExpressionState:
    if isinstance(value, TypeParameter):
        return value.type_state()
    if isinstance(value, PropertyDeclaration):
        return value.inline_type()
    if isinstance(value, (Ref, Declaration)):
        return ReferenceTypeState(as_decl_ref(value, VALUE_KINDS, "generic body"))
    raise AuthoringError("generic body must be a property, schema, or type parameter")


def _define_generic(factory: Callable[..., object]) -> GenericDefinitionProperty:
    arity = len(inspect.signature(factory).parameters)
    if arity < 1:
        raise AuthoringError("prop.generic.define requires positional callback parameters")
    parameters = tuple(
        TypeParameter(_GENERIC_NAMES[index] if index < len(_GENERIC_NAMES) else f"P{index + 1}")
        for index in range(arity)
    )
    return GenericDefinitionProperty(parameters, _body_expression(factory(*parameters)))


# --------------------------------------------------------------------------------------
# The ``prop`` namespace
# --------------------------------------------------------------------------------------

_STRING_FORMATS: dict[str, StringFormat] = {
    "email": "email",
    "url": "url",
    "uri": "uri",
    "slug": "slug",
    "hostname": "hostname",
    "ip": "ip",
    "ipv4": "ipv4",
    "ipv6": "ipv6",
    "uuid": "uuid",
    "ulid": "ulid",
    "base64": "base64",
    "hex": "hex",
    "jwt": "jwt",
    "html": "html",
    "markdown": "markdown",
    "md": "markdown",
    "json": "json",
    "yaml": "yaml",
    "xml": "xml",
    "csv": "csv",
    "phone": "phone",
    "e164": "e164",
    "semver": "semver",
    "mime_type": "mime-type",
    "locale": "locale",
    "language_tag": "language-tag",
    "country_code": "country-code",
    "currency_code": "currency-code",
    "path": "path",
    "file_path": "file-path",
    "file_name": "file-name",
    "regex": "regex",
    "hex_color": "hex-color",
}


_Real: TypeAlias = "int | float"


class _StringApi:
    def __call__(self) -> StringProperty:
        return StringProperty("text")

    def text(self) -> StringProperty:
        return StringProperty("text")

    def format(self, format: StringFormat) -> StringProperty:
        return StringProperty("format", format)

    def __getattr__(self, name: str) -> Callable[[], StringProperty]:
        canonical = _STRING_FORMATS.get(name)
        if canonical is None:
            raise AttributeError(name)
        return lambda: StringProperty("format", canonical)


class _NumberApi:
    def __call__(self) -> NumberProperty:
        return NumberProperty("number")

    def format(
        self,
        format: str,
        *,
        kind: NumberKind = "number",
        range: Mapping[str, _Real] | None = None,
        multiple_of: _Real | None = None,
    ) -> NumberProperty:
        return NumberProperty(kind, format=format, range=_range(range), multiple_of=multiple_of)

    def integer(
        self,
        *,
        format: str | None = None,
        range: Mapping[str, _Real] | None = None,
        multiple_of: _Real | None = None,
        bits: int | None = None,
        unsigned: bool | None = None,
    ) -> NumberProperty:
        return NumberProperty(
            "integer",
            format=format,
            range=_range(range),
            multiple_of=multiple_of,
            bits=bits,
            unsigned=unsigned,
        )

    def decimal(
        self,
        *,
        precision: int,
        scale: int,
        format: str | None = None,
        range: Mapping[str, _Real] | None = None,
        multiple_of: _Real | None = None,
    ) -> NumberProperty:
        return NumberProperty(
            "decimal",
            format=format,
            precision=precision,
            scale=scale,
            range=_range(range),
            multiple_of=multiple_of,
        )

    def float(
        self,
        *,
        format: str | None = None,
        range: Mapping[str, _Real] | None = None,
        multiple_of: _Real | None = None,
    ) -> NumberProperty:
        return NumberProperty("float", format=format, range=_range(range), multiple_of=multiple_of)

    def double(
        self,
        *,
        format: str | None = None,
        range: Mapping[str, _Real] | None = None,
        multiple_of: _Real | None = None,
    ) -> NumberProperty:
        return NumberProperty("double", format=format, range=_range(range), multiple_of=multiple_of)

    def _int(self, bits: int, unsigned: bool) -> NumberProperty:
        return NumberProperty(
            "integer", format=f"{'u' if unsigned else ''}int{bits}", bits=bits, unsigned=unsigned
        )

    def int8(self) -> NumberProperty:
        return self._int(8, False)

    def int16(self) -> NumberProperty:
        return self._int(16, False)

    def int32(self) -> NumberProperty:
        return self._int(32, False)

    def int64(self) -> NumberProperty:
        return self._int(64, False)

    def uint8(self) -> NumberProperty:
        return self._int(8, True)

    def uint16(self) -> NumberProperty:
        return self._int(16, True)

    def uint32(self) -> NumberProperty:
        return self._int(32, True)

    def uint64(self) -> NumberProperty:
        return self._int(64, True)

    def float32(self) -> NumberProperty:
        return NumberProperty("float", format="float32")

    def float64(self) -> NumberProperty:
        return NumberProperty("double", format="float64")

    def _bounded(
        self,
        format: str,
        min: _Real | None = None,
        max: _Real | None = None,
        kind: NumberKind = "number",
    ) -> NumberProperty:
        return NumberProperty(kind, format=format, range=range_state(min, max))

    def positive(self) -> NumberProperty:
        return NumberProperty("number", format="positive")

    def negative(self) -> NumberProperty:
        return NumberProperty("number", format="negative")

    def ratio(self) -> NumberProperty:
        return NumberProperty("number", format="ratio")

    def non_negative(self) -> NumberProperty:
        return self._bounded("non-negative", min=0)

    def non_positive(self) -> NumberProperty:
        return self._bounded("non-positive", max=0)

    def positive_integer(self) -> NumberProperty:
        return self._bounded("positive-integer", min=1, kind="integer")

    def non_negative_integer(self) -> NumberProperty:
        return self._bounded("non-negative-integer", min=0, kind="integer")

    def negative_integer(self) -> NumberProperty:
        return self._bounded("negative-integer", max=-1, kind="integer")

    def non_positive_integer(self) -> NumberProperty:
        return self._bounded("non-positive-integer", max=0, kind="integer")

    def percentage(self) -> NumberProperty:
        return self._bounded("percentage", 0, 100)

    def probability(self) -> NumberProperty:
        return self._bounded("probability", 0, 1)

    def latitude(self) -> NumberProperty:
        return self._bounded("latitude", -90, 90)

    def longitude(self) -> NumberProperty:
        return self._bounded("longitude", -180, 180)

    def port(self) -> NumberProperty:
        return self._bounded("port", 0, 65535, "integer")

    def http_status(self) -> NumberProperty:
        return self._bounded("http-status", 100, 599, "integer")

    def counter(self) -> NumberProperty:
        return self._bounded("counter", min=0, kind="integer")

    def quantity(self) -> NumberProperty:
        return self._bounded("quantity", min=0)

    def money(
        self,
        *,
        precision: int | None = None,
        scale: int | None = None,
        minor_units: bool = False,
        currency: str | None = None,
        range: Mapping[str, _Real] | None = None,
        multiple_of: _Real | None = None,
    ) -> NumberProperty:
        """Money as a decimal (``precision``/``scale``) or, with ``minor_units``, integer cents."""

        if minor_units:
            if precision is not None or scale is not None:
                raise AuthoringError("money in minor units takes no precision or scale")
            return NumberProperty(
                "integer",
                format="money",
                currency=currency,
                minor_units=True,
                range=_range(range),
                multiple_of=multiple_of,
            )
        if precision is None or scale is None:
            raise AuthoringError("money in major units requires precision and scale")
        return NumberProperty(
            "decimal",
            format="money",
            precision=precision,
            scale=scale,
            currency=currency,
            range=_range(range),
            multiple_of=multiple_of,
        )

    def rating(self, *, min: _Real = 0, max: _Real = 5) -> NumberProperty:
        return self._bounded("rating", min, max)

    def score(self, *, min: _Real = 0, max: _Real = 100) -> NumberProperty:
        return self._bounded("score", min, max)

    def year(self) -> NumberProperty:
        return self._bounded("year", 1, 9999, "integer")

    def month(self) -> NumberProperty:
        return self._bounded("month", 1, 12, "integer")

    def day(self) -> NumberProperty:
        return self._bounded("day", 1, 31, "integer")

    def hour(self) -> NumberProperty:
        return self._bounded("hour", 0, 23, "integer")

    def minute(self) -> NumberProperty:
        return self._bounded("minute", 0, 59, "integer")

    def second(self) -> NumberProperty:
        return self._bounded("second", 0, 59, "integer")


def _range(value: Mapping[str, _Real] | None) -> RangeState | None:
    if value is None:
        return None
    return range_state(value.get("min"), value.get("max"))


class _TemporalApi:
    def date(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("date", **options)

    def time(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("time", **options)

    def datetime(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("date-time", **options)

    def instant(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("instant", **options)

    def zoned_datetime(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("zoned-date-time", **options)

    def duration(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("duration", **options)

    def interval(self, point: Ref, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("interval", point=point, **options)

    def year_month(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("year-month", **options)

    def month_day(self, **options: Unpack[TemporalOptions]) -> TemporalProperty:
        return TemporalProperty("month-day", **options)


class _GenericApi:
    def define(self, factory: Callable[..., object]) -> GenericDefinitionProperty:
        return _define_generic(factory)

    def apply(
        self, target: Ref, arguments: list[PropertyInput] | tuple[PropertyInput, ...]
    ) -> GenericApplicationProperty:
        return GenericApplicationProperty(target, tuple(arguments))


class _PropApi:
    """Reusable value meaning, mirroring the TypeScript ``property`` namespace."""

    string = _StringApi()
    number = _NumberApi()
    temporal = _TemporalApi()
    generic = _GenericApi()

    @staticmethod
    def boolean() -> BooleanProperty:
        return BooleanProperty()

    @staticmethod
    def json(document: Ref | None) -> JsonProperty:
        return JsonProperty(document)

    @staticmethod
    def file(media_types: tuple[str, ...], max_bytes: int | None) -> FileProperty:
        return FileProperty(media_types, max_bytes)

    @staticmethod
    def literal(value: CanonicalScalar | None) -> LiteralProperty:
        return LiteralProperty(value)

    @staticmethod
    def enum(values: EnumInput) -> EnumProperty:
        return EnumProperty(values)

    @staticmethod
    def composite(fields: Mapping[str, FieldSpec]) -> CompositeProperty:
        return CompositeProperty(fields)

    @staticmethod
    def union(
        *,
        discriminant: str,
        members: Mapping[str, PropertyInput],
        representation: Literal["adjacent", "internal"] | None = None,
    ) -> UnionProperty:
        return UnionProperty(discriminant, members, representation=representation)

    @staticmethod
    def record(keys: PropertyInput, values: PropertyInput) -> RecordProperty:
        return RecordProperty(keys, values)

    @staticmethod
    def tuple(*items: PropertyInput) -> TupleProperty:
        return TupleProperty(items)


prop = _PropApi()


def nullable_type(value: TypeExpressionState) -> TypeExpressionState:
    return NullableTypeState(value)


def array_type(
    value: TypeExpressionState, length: LengthState | None = None
) -> TypeExpressionState:
    return ArrayTypeState(value, length)
