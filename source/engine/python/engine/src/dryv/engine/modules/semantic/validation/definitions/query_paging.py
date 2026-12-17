"""Checks for what a query compares with and how it pages."""

from __future__ import annotations

from dryv.engine.contracts.semantic import BooleanProperty, DryvIR, NumberProperty, StringProperty
from dryv.engine.contracts.semantic.definitions.queries import Query, QueryComparison, QueryPages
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


def require_optional_limit(query: Query, limit: str, default: int | None) -> None:
    """A default page size only means something when the caller may leave the limit out."""
    parameter = query.parameters.get(limit)
    if default is not None and parameter is not None and not parameter.optional:
        raise ValueError(f"default_limit needs the limit parameter {limit!r} to be optional")


def validate_pages(ir: DryvIR, query: Query, pages: QueryPages) -> None:
    """Page number and size are two different integer parameters; the order must be stable."""
    if query.cardinality != "many" or pages.page == pages.size:
        raise ValueError("paging requires many results and distinct page and size parameters")
    for name in (pages.page, pages.size):
        parameter = query.parameters.get(name)
        number = None if parameter is None else primitive(ir, parameter.value.ref)
        if not isinstance(number, NumberProperty) or number.kind != "integer":
            raise ValueError(f"paging parameter {name!r} must be an integer")
    require_optional_limit(query, pages.size, pages.default_size)


def validate_keyset(ir: DryvIR, query: Query, root: str) -> None:
    keyset = query.keyset
    assert keyset is not None
    key = effective_primary_key(ir, root)
    if query.cardinality != "many":
        raise ValueError("keyset paging requires many results")
    if not key:
        raise ValueError(f"keyset paging needs a primary key on {root}")
    fields = dict(effective_fields(ir, root))
    if any(fields[name].sensitive for name in key if name in fields):
        raise ValueError("a cursor would expose a sensitive primary key")
    for item in query.order:
        if item.column.path:
            raise ValueError("keyset paging orders by the root's own columns")
        if fields[item.column.field.field].sensitive:
            raise ValueError("a cursor would expose a sensitive order column")
    cursor = query.parameters.get(keyset.after)
    text = None if cursor is None else primitive(ir, cursor.value.ref)
    if cursor is None or not cursor.optional or not isinstance(text, StringProperty):
        raise ValueError(f"cursor parameter {keyset.after!r} must be an optional string")
    if any(
        isinstance(predicate, QueryComparison) and predicate.parameter == keyset.after
        for predicate in query.where
    ):
        raise ValueError("the cursor parameter cannot also filter")
    limit = query.parameters.get(keyset.limit)
    number = None if limit is None else primitive(ir, limit.value.ref)
    if (
        not isinstance(number, NumberProperty)
        or number.kind != "integer"
        or keyset.limit == keyset.after
    ):
        raise ValueError(f"keyset limit parameter {keyset.limit!r} must be an integer")
    require_optional_limit(query, keyset.limit, keyset.default_limit)
