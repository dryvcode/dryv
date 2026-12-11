"""Checks for what a query compares with and how it pages."""

from __future__ import annotations

from dryv.engine.contracts.semantic import BooleanProperty, DryvIR, NumberProperty, StringProperty
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import _registry_name

from .schema_storage import effective_primary_key


def primitive(ir: DryvIR, pointer: str) -> NumberProperty | StringProperty | None:
    name = _registry_name(pointer, "properties/primitives")
    item = ir.properties.primitives.get(name) if name is not None else None
    return item if isinstance(item, (NumberProperty, StringProperty)) else None


def validate_constant(ir: DryvIR, ref: str | None, constant: bool | int | float | str) -> None:
    """A constant must be a value of the column's property: a string, a number, a boolean or an enum value."""
    name = None if ref is None else _registry_name(ref, "properties/primitives")
    primitive = ir.properties.primitives.get(name) if name is not None else None
    if isinstance(primitive, StringProperty) and isinstance(constant, str):
        return
    if (
        isinstance(primitive, NumberProperty)
        and isinstance(constant, (int, float))
        and not isinstance(constant, bool)
    ):
        return
    if isinstance(primitive, BooleanProperty) and isinstance(constant, bool):
        return
    enum_name = None if ref is None else _registry_name(ref, "properties/enums")
    enum = ir.properties.enums.get(enum_name) if enum_name is not None else None
    if enum is not None and any(member.value == constant for member in enum.values.values()):
        return
    raise ValueError(f"constant {constant!r} is not a value of the column's property")


def validate_keyset(ir: DryvIR, query: Query, root: str) -> None:
    keyset = query.keyset
    assert keyset is not None
    key = effective_primary_key(ir, root)
    if query.cardinality != "many":
        raise ValueError("keyset paging requires many results")
    if not key:
        raise ValueError(f"keyset paging needs a primary key on {root}")
    if len(keyset.after) != len(key) or len(set(keyset.after)) != len(keyset.after):
        raise ValueError(
            f"keyset paging needs one distinct cursor parameter for each primary key column ({', '.join(key)})"
        )
    fields = dict(effective_fields(ir, root))
    for name, column in zip(keyset.after, key, strict=True):
        parameter = query.parameters.get(name)
        if parameter is None or not parameter.optional or parameter.value.ref != fields[column].ref:
            raise ValueError(
                f"cursor parameter {name!r} must be an optional parameter of the type of key column {column!r}"
            )
    ordered = [
        (item.column.field.field, item.direction) for item in query.order if not item.column.path
    ]
    if query.order and (
        len(ordered) != len(query.order) or ordered != [(column, "asc") for column in key]
    ):
        raise ValueError(
            "keyset paging orders by the whole primary key ascending; declare that order or none"
        )
    limit = query.parameters.get(keyset.limit)
    number = None if limit is None else primitive(ir, limit.value.ref)
    if (
        not isinstance(number, NumberProperty)
        or number.kind != "integer"
        or keyset.limit in keyset.after
    ):
        raise ValueError(f"keyset limit parameter {keyset.limit!r} must be an integer")
