"""Full-text matching, ordering and aggregate counts share the root read's access rules."""

from __future__ import annotations

from collections.abc import Iterator

from dryv.engine.contracts.semantic import DryvIR, NumberProperty, SchemaField, StringProperty
from dryv.engine.contracts.semantic.definitions.queries import (
    FullTextSearch,
    Query,
    QueryColumn,
    QueryOrder,
)
from dryv.engine.modules.semantic.query_paths import resolve_query_column
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import _registry_name

from .query_paging import primitive


def search_columns(search: FullTextSearch) -> Iterator[QueryColumn]:
    for field in (*search.fields, *search.facets.values()):
        yield QueryColumn(field=field)
    for choice in search.orders.values():
        if isinstance(choice, QueryOrder):
            yield choice.column


def validate_full_text(ir: DryvIR, query: Query, root: str, search: FullTextSearch) -> None:
    if query.keyset is None or query.cardinality != "many":
        raise ValueError("full-text search requires a keyset read over many rows")
    reserved = {query.keyset.after, query.keyset.limit}
    parameter = query.parameters.get(search.parameter)
    text = None if parameter is None else primitive(ir, parameter.value.ref)
    if (
        parameter is None
        or search.parameter in reserved
        or parameter.absent is not None
        or not isinstance(text, StringProperty)
        or text.kind != "text"
    ):
        raise ValueError("the search parameter must be a distinct text input")
    if len({item.field for item in search.fields}) != len(search.fields):
        raise ValueError("search fields must be distinct")
    for column in search_columns(search):
        if column.path:
            raise ValueError("search uses the root schema's own fields")
        _, field = resolve_query_column(ir, root, column)
        if field.sensitive or field.ref is None:
            raise ValueError("search cannot disclose sensitive or anonymous fields")
        if column.field in search.fields:
            prop = primitive(ir, field.ref)
            if not isinstance(prop, StringProperty) or prop.kind != "text":
                raise ValueError("full-text fields must store text")
        primitive_name = _registry_name(field.ref, "properties/primitives")
        prop_value = ir.properties.primitives.get(primitive_name) if primitive_name else None
        if prop_value is not None and prop_value.type in {"file", "json"}:
            raise ValueError("file and document fields cannot be grouped or ordered")
        if column.field in search.facets.values() and not (
            prop_value is not None or field.ref.startswith("#/properties/enums/")
        ):
            raise ValueError("facet fields need a scalar or enumerated property")
    if not all(alias.isidentifier() for alias in search.facets):
        raise ValueError("facet names must be identifiers")
    if bool(search.orders) != (search.sort is not None):
        raise ValueError("a sort parameter and its orders must be declared together")
    if search.sort is not None:
        sort = query.parameters.get(search.sort)
        if sort is None or sort.optional or search.sort in reserved | {search.parameter}:
            raise ValueError("the search sort parameter must be distinct and required")
        enum_name = _registry_name(sort.value.ref, "properties/enums")
        enum = None if enum_name is None else ir.properties.enums.get(enum_name)
        if enum is None or {item.value for item in enum.values.values()} != set(search.orders):
            raise ValueError("search orders must exactly cover the sort enum's values")
        if "relevance" not in search.orders.values():
            raise ValueError("a ranked read must offer a relevance order")
    common = [order.column.field.field for order in query.order]
    if len(common) != len(set(common)) or any(
        isinstance(order, QueryOrder) and order.column.field.field in common
        for order in search.orders.values()
    ):
        raise ValueError("a search order cannot repeat a tie-breaker")


def validate_facet_output(
    ir: DryvIR, query: Query, search: FullTextSearch, field: SchemaField
) -> None:
    schema = None if field.ref is None else _registry_name(field.ref, "schemas")
    if not schema or field.array is not None or field.nullable or field.optional:
        raise ValueError("facets require a single required object")
    groups = dict(effective_fields(ir, schema))
    if groups.keys() != search.facets.keys():
        raise ValueError("the facet output must cover the declared facets exactly")
    for alias, ref in search.facets.items():
        group = groups[alias]
        name = None if group.ref is None else _registry_name(group.ref, "schemas")
        if not name or group.array is None or group.optional or group.nullable:
            raise ValueError(f"facet {alias!r} must return a required array of buckets")
        bucket = dict(effective_fields(ir, name))
        if set(bucket) != {"value", "count"} or any(
            item.optional or item.nullable or item.array is not None for item in bucket.values()
        ):
            raise ValueError("a facet bucket requires scalar value and count fields")
        count = primitive(ir, bucket["count"].ref or "")
        _, source = resolve_query_column(
            ir, query.root.ref.removeprefix("#/schemas/"), QueryColumn(field=ref)
        )
        if (
            bucket["value"].ref != source.ref
            or not isinstance(count, NumberProperty)
            or count.kind != "integer"
        ):
            raise ValueError(f"facet {alias!r} needs the source value type and an integer count")
