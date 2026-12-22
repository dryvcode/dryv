from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, TypeAlias

from dryv.engine.contracts.semantic.foundation.naming import is_qualified_name, split_qualified_name

_ACRONYM_BOUNDARY = re.compile(r"([A-Z]+)([A-Z][a-z])")
_CASE_BOUNDARY = re.compile(r"([a-z0-9])([A-Z])")
_SEPARATOR = re.compile(r"[^A-Za-z0-9]+")

NameVariant: TypeAlias = Literal[
    "raw",
    "local",
    "qualified",
    "camel",
    "pascal",
    "snake",
    "kebab",
    "constant",
    "title",
    "scoped",
]


@dataclass(frozen=True, slots=True)
class NameVariants:
    raw: str
    local: str
    qualified: str | None
    group: str | None
    group_camel: str | None
    group_pascal: str | None
    group_snake: str | None
    group_kebab: str | None
    group_constant: str | None
    group_title: str | None
    camel: str
    pascal: str
    snake: str
    kebab: str
    constant: str
    title: str
    scoped: str | None = None


def _words(value: str) -> list[str]:
    normalized = _ACRONYM_BOUNDARY.sub(r"\1 \2", value)
    normalized = _CASE_BOUNDARY.sub(r"\1 \2", normalized)
    normalized = _SEPARATOR.sub(" ", normalized)
    return [part.lower() for part in normalized.split() if part]


def _stem(value: str, local: str, owner: str | None) -> str:
    """A derived property keeps its family, even when several families share a leaf."""
    if owner is None:
        return local
    prefix = owner.removeprefix("#/groups/") + "."
    return value.removeprefix(prefix) if value.startswith(prefix) else local


def name_variant(value: str, variant: NameVariant, owner: str | None = None) -> str | None:
    local = value
    qualified: str | None = None
    if is_qualified_name(value):
        _, local = split_qualified_name(value)
        qualified = value

    if variant == "raw":
        return local
    if variant == "local":
        return local
    if variant == "qualified":
        return qualified

    words = _words(_stem(value, local, owner)) or [local.lower()]
    if variant == "camel":
        return words[0] + "".join(word[:1].upper() + word[1:] for word in words[1:])
    if variant == "pascal":
        return "".join(word[:1].upper() + word[1:] for word in words)
    if variant == "snake":
        return "_".join(words)
    if variant == "kebab":
        return "-".join(words)
    if variant == "constant":
        return "_".join(words).upper()
    if variant == "title":
        return " ".join(word[:1].upper() + word[1:] for word in words)
    if variant == "scoped":
        return None
    raise AssertionError(f"unhandled name variant {variant!r}")


@lru_cache(maxsize=65536)
def name_variants(value: str, owner: str | None = None) -> NameVariants:
    """Pure in `value` and the result is frozen, so equal names share one computed instance."""
    group: str | None = None
    local = value
    qualified: str | None = None
    if is_qualified_name(value):
        group, local = split_qualified_name(value)
        qualified = value

    words = _words(_stem(value, local, owner)) or [local.lower()]
    pascal = "".join(word[:1].upper() + word[1:] for word in words)
    camel = words[0] + "".join(word[:1].upper() + word[1:] for word in words[1:])
    group_words = _words(group) if group is not None else []
    group_pascal = "".join(word[:1].upper() + word[1:] for word in group_words)
    group_camel = (
        group_words[0] + "".join(word[:1].upper() + word[1:] for word in group_words[1:])
        if group_words
        else None
    )
    return NameVariants(
        raw=local,
        local=local,
        qualified=qualified,
        group=group,
        group_camel=group_camel,
        group_pascal=group_pascal or None,
        group_snake="_".join(group_words) or None,
        group_kebab="-".join(group_words) or None,
        group_constant="_".join(group_words).upper() or None,
        group_title=(
            " ".join(word[:1].upper() + word[1:] for word in group_words) if group_words else None
        ),
        camel=camel,
        pascal=pascal,
        snake="_".join(words),
        kebab="-".join(words),
        constant="_".join(words).upper(),
        title=" ".join(word[:1].upper() + word[1:] for word in words),
    )
