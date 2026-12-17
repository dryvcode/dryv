"""Class-style declarations: a class body states the concept, a group decorator registers it.

`@docs.failure class NotFound(Failure)`, `@docs.policy`, `@docs.event` and `@docs.operation` read
their class attributes and register the same declarations the value forms register. The name is the
class name. A base is a class declared with `abstract=True`; a child adds to the attributes it
inherits and only abstract classes are parents.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from dryv.author.modules.foundation.core import AuthoringError

# Attributes whose values add up through bases instead of being replaced.
ACCUMULATING = frozenset(
    {"policies", "failures", "tags", "roles", "notes", "emits", "on", "across", "clears"}
)


class Abstractable:
    """Lets a class say `abstract=True` and records it on that class only."""

    __dryv_abstract__: bool = False

    def __init_subclass__(cls, abstract: bool = False, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.__dryv_abstract__ = abstract


class Operation(Abstractable):
    """The base of a class-style operation; its words are class attributes, read by the group."""


class Failure(Abstractable):
    """The base of a class-style failure; the code comes from the name, the message from the comment."""


class Policy(Abstractable):
    """The base of a class-style policy: one of rule, decides or custom."""


class Event(Abstractable):
    """The base of a class-style event: its payload and delivery are class attributes."""


def is_abstract(cls: type) -> bool:
    return bool(cls.__dict__.get("__dryv_abstract__", False))


def abstract_parent(cls: type) -> type | None:
    """The one abstract base a class extends, or None; a concrete base is an error."""
    parents = [item for item in cls.__bases__ if issubclass(item, Abstractable)]
    parents = [item for item in parents if item.__module__ != __name__]
    if len(parents) > 1:
        raise AuthoringError(f"{cls.__name__} extends more than one base; a class has one parent")
    if not parents:
        return None
    if not is_abstract(parents[0]):
        raise AuthoringError(
            f"{cls.__name__} extends {parents[0].__name__}, which is not abstract; "
            "only a class declared with abstract=True is a parent"
        )
    return parents[0]


def declared(cls: type, known: frozenset[str], kind: str, *, own: bool = False) -> dict[str, Any]:
    """The attributes of a class and its abstract bases, base first; unknown names are errors.

    With `own`, only the class itself: its bases are IR parents and are merged by the Engine.
    """
    chain: list[type] = []
    for item in reversed(cls.__mro__):
        if item is cls or (not own and item.__dict__.get("__dryv_abstract__", False)):
            chain.append(item)
    result: dict[str, Any] = {}
    for item in chain:
        for name, value in vars(item).items():
            if name.startswith("_") or (callable(value) and name not in known):
                continue
            if name not in known:
                raise AuthoringError(
                    f"{kind} {cls.__name__} declares {name!r}, which is not a {kind} word"
                )
            if name in ACCUMULATING:
                previous = result.get(name, ())
                result[name] = (*previous, *_as_tuple(value))
            else:
                result[name] = value
    return result


def inherited_word(cls: type, name: str) -> Any:
    """A word an abstract base wrote that the class itself did not: shared, never merged in the IR."""
    for item in cls.__mro__[1:]:
        if item.__dict__.get("__dryv_abstract__", False) and name in item.__dict__:
            return item.__dict__[name]
    return None


def _as_tuple(value: Any) -> tuple[Any, ...]:
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(value)
    return (value,)


def snake(name: str) -> str:
    """`CheckoutId` becomes `checkout_id`."""
    return screaming(name).lower()


def screaming(name: str) -> str:
    """`NotFound` becomes `NOT_FOUND`."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).upper()


def docstring(cls: type) -> str | None:
    text = cls.__dict__.get("__doc__")
    if not isinstance(text, str):
        return None
    lines = [line.strip() for line in text.strip().splitlines()]
    return " ".join(line for line in lines if line) or None


def apply_all(items: Sequence[Any], apply: Callable[[Any], object]) -> None:
    for item in items:
        apply(item)


def reject_missing(values: Mapping[str, Any], required: str, kind: str, name: str) -> None:
    if required not in values:
        raise AuthoringError(f"{kind} {name} needs {required}")


def apply_metadata(target: Any, words: dict[str, Any]) -> None:
    """Give a declaration the tags, roles and notes its class wrote."""
    if "tags" in words:
        target.tags(*words["tags"])
    if "roles" in words:
        target.roles(*words["roles"])
    for note in words.get("notes", ()):
        target.notes(note.kind, note.text)
