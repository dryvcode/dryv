"""Several schemas as one flat operation input."""

from __future__ import annotations

from typing import cast

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.schema.fields import Field, Input, Schema, fields_of


def spread(*sources: type[Schema]) -> type[Input]:
    """Take every field of two or more schemas as one flat inline input.

    A field name in two schemas is an error, never an override. The result is an author-only
    field-port declaration, so each field keeps only its value reference, `optional()` and
    `sensitive()`; use one schema as the input when a field needs more.
    """
    if len(sources) < 2:
        raise AuthoringError("spread() takes two or more schemas; use the schema itself for one")
    members: dict[str, Field[object]] = {}
    origin: dict[str, str] = {}
    for source in sources:
        if not (isinstance(source, type) and issubclass(source, Schema)):
            raise AuthoringError("spread() takes schema classes")
        for name, field in fields_of(source).items():
            if name in members:
                raise AuthoringError(
                    f"spread(): field {name!r} is in both {origin[name]} and {source.__name__}"
                )
            members[name] = Field.project(cast("Field[object]", field))
            origin[name] = source.__name__
    if not members:
        raise AuthoringError("spread() needs at least one field")
    result = cast("type[Input]", type("Spread", (Input,), members))
    # The schemas an operation lists, so a scope that names one is matched by identity.
    result.__dryv_members__ = sources  # type: ignore[attr-defined]
    return result
