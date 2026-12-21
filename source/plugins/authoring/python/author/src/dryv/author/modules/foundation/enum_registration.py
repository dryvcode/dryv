"""Class-preserving enum registration contracts and owned reference lookup."""

from __future__ import annotations

from typing import Protocol

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.values import E, EnumSpec, PropertyInfo

_REFERENCE_ATTRIBUTE = "_dryv_property_reference"


class EnumBuilder(Protocol):
    def __call__(self, value: type[E]) -> EnumSpec[E]: ...


class EnumRule:
    """`Property.enum()` on a plain class: the class attributes are the values."""


class EnumDecorator(Protocol):
    def __call__(self, enum: type[E]) -> type[E]: ...


def enum_reference(value: type[object]) -> PropertyInfo:
    reference = vars(value).get(_REFERENCE_ATTRIBUTE)
    if not isinstance(reference, PropertyInfo):
        raise AuthoringError("Enum classes must be registered before use as properties")
    return reference


def bind_enum(value: type[object], reference: PropertyInfo) -> None:
    setattr(value, _REFERENCE_ATTRIBUTE, reference)


def require_unregistered_enum(value: type[object]) -> None:
    from enum import Enum

    if not isinstance(value, type) or not issubclass(value, Enum):
        raise AuthoringError("Property.enum decorators require an Enum subclass")
    if _REFERENCE_ATTRIBUTE in vars(value):
        raise AuthoringError("Enum class is already registered as a property")
