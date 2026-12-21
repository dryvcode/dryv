"""Register class-authored properties as ordinary, complete owned declarations."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Generic, TypeVar, cast, get_args, get_origin

from dryv.author.modules.foundation.core import AuthoringError, require_scoped_key
from dryv.author.modules.foundation.values import PropertyInfo, PropertySpec

if TYPE_CHECKING:
    from dryv.author.modules.foundation.property import Property

T = TypeVar("T")
P = TypeVar("P")


class FamilyContract(Generic[T]):
    base: PropertySpec[T]


def register_family(
    name: str,
    family: type[P],
    register: Callable[[str, PropertySpec[object]], Property[object]],
    existing: set[str],
) -> type[P]:
    from dryv.author.modules.foundation.properties import (
        BooleanProperty,
        FileProperty,
        LiteralProperty,
        NumberProperty,
        RecordProperty,
        StringProperty,
        TemporalProperty,
        TupleProperty,
    )
    from dryv.author.modules.foundation.property import Property

    require_scoped_key(name, "property family name")
    if family.__bases__ != (Property,):
        raise AuthoringError(
            "Property families require a direct Property[T] subclass; inheritance is unsupported"
        )
    members: dict[str, PropertySpec[object]] = {
        key: value for key, value in vars(family).items() if isinstance(value, PropertySpec)
    }
    base = members.get("base")
    if base is None or base._derived_from is not None:
        raise AuthoringError("A property family requires one non-derived base contract")
    # Runtime validation complements the inherited generic base annotation for untyped callers.
    bases = cast(tuple[object, ...], vars(family).get("__orig_bases__", ()))
    expected = next((get_args(value)[0] for value in bases if get_origin(value) is Property), None)
    declaration = base.declaration
    actual: type[object] | None = base._value_type or base._shape
    if isinstance(declaration, (StringProperty, TemporalProperty)):
        actual = str
    elif isinstance(declaration, NumberProperty):
        actual = int if declaration._kind == "integer" else float
    elif isinstance(declaration, BooleanProperty):
        actual = bool
    elif isinstance(declaration, FileProperty):
        actual = bytes
    elif isinstance(declaration, RecordProperty):
        actual = dict
    elif isinstance(declaration, TupleProperty):
        actual = tuple
    elif isinstance(declaration, LiteralProperty):
        actual = type(declaration._value)
    if (
        actual is not None
        and expected is not None
        and (get_origin(expected) or expected) is not actual
    ):
        raise AuthoringError("Property family base is incompatible with its declared value type")
    if len({id(member) for member in members.values()}) != len(members):
        raise AuthoringError("A property member declaration cannot be reused")
    registrations: list[tuple[str, PropertySpec[object]]] = []
    for key, member in members.items():
        if member._binding.owner is not None:
            raise AuthoringError("A property member declaration cannot be reused")
        if key != "base" and member._derived_from is not base.declaration:
            raise AuthoringError("Property alternatives must derive from their family's base")
        identity = name if key == "base" else member._variant_name or f"{name}.{key}"
        for component in identity.split("."):
            require_scoped_key(component, "property identity component")
        if identity in existing or any(identity == prior for prior, _ in registrations):
            raise AuthoringError(f"duplicate property registration name: {identity}")
        registrations.append((identity, member))
    for identity, member in registrations:
        reference = register(identity, member)
        member._binding.owner = family
        member._binding.ref = reference.ref
    return family


def family_reference(value: type[object]) -> PropertyInfo:
    base = vars(value).get("base")
    if (
        not isinstance(base, PropertySpec)
        or base._binding.owner is not value
        or base._binding.ref is None
    ):
        raise AuthoringError("Property families must be registered before use")
    return PropertyInfo(base._binding.ref, base._shape)
