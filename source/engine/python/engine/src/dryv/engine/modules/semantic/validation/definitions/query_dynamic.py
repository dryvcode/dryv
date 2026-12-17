"""Request-time sort, search and select of a read."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, SchemaField
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryColumn,
    QueryDynamic,
    QueryDynamicInput,
)
from dryv.engine.modules.semantic.query_paths import resolve_query_column

from .schema_fields import find_capabilities


def _text_parameter(query: Query, item: QueryDynamicInput, what: str, array: bool) -> None:
    parameter = query.parameters.get(item.parameter)
    if parameter is None:
        raise ValueError(f"the {what} input {item.parameter!r} is a parameter of the read")
    if not parameter.optional:
        raise ValueError(f"the {what} input {item.parameter!r} must be optional")
    if (parameter.array is True) != array:
        raise ValueError(
            f"the {what} input {item.parameter!r} is {'a list' if array else 'one value'}"
        )


def _fields(
    ir: DryvIR, root: str, item: QueryDynamicInput, what: str
) -> list[tuple[str, SchemaField]]:
    names = [field.field for field in item.fields]
    if len(set(names)) != len(names):
        raise ValueError(f"{what} fields must be distinct")
    found: list[tuple[str, SchemaField]] = []
    for name, ref in zip(names, item.fields, strict=True):
        _, field = resolve_query_column(ir, root, QueryColumn(path=[], field=ref))
        if field.sensitive or field.ref is None:
            raise ValueError(f"{what} cannot name sensitive or anonymous field {name!r}")
        found.append((name, field))
    return found


def validate_dynamic(ir: DryvIR, query: Query, root: str, dynamic: QueryDynamic) -> None:
    inputs = [item for item in (dynamic.sort, dynamic.search, dynamic.select) if item is not None]
    if len({item.parameter for item in inputs}) != len(inputs):
        raise ValueError("sort, search and select are three different inputs")
    reserved = {
        name
        for paging in (query.page, query.keyset, query.pages)
        if paging is not None
        for name in paging.model_dump(include={"limit", "offset", "after", "page", "size"}).values()
        if isinstance(name, str)
    }
    if any(item.parameter in reserved for item in inputs):
        raise ValueError("a dynamic input cannot also be a paging input")
    if dynamic.sort is not None and query.keyset is not None:
        raise ValueError("a caller-chosen sort cannot change the order a keyset cursor follows")
    if dynamic.sort is not None:
        _text_parameter(query, dynamic.sort, "sort", False)
        for name, field in _fields(ir, root, dynamic.sort, "sort"):
            if not find_capabilities(ir, field)[1]:
                raise ValueError(f"field {name!r} cannot be sorted")
    if dynamic.search is not None:
        _text_parameter(query, dynamic.search, "search", False)
        for name, field in _fields(ir, root, dynamic.search, "search"):
            if not find_capabilities(ir, field)[2]:
                raise ValueError(f"field {name!r} cannot be searched")
    if dynamic.select is not None:
        _text_parameter(query, dynamic.select, "select", True)
        _fields(ir, root, dynamic.select, "select")
