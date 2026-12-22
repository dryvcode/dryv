"""Effective Schema views: fields and invariants through projection and inheritance."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.engine.contracts.semantic import (
    ContextExpression,
    DryvIR,
    ExpressionRef,
    ExpressionValue,
    SchemaField,
    SchemaInvariant,
)
from dryv.engine.contracts.semantic.definitions.expressions import SpatialExpression
from dryv.engine.contracts.semantic.definitions.queries import (
    QueryAggregateSelection,
    QueryColumn,
    QueryCountSelection,
    QueryExistsSelection,
    QueryExpressionSelection,
    QueryFieldSelection,
    QueryRelatedSelection,
    QueryRelation,
    QueryResultSource,
    QuerySelection,
)
from dryv.engine.contracts.semantic.definitions.schemas import FieldArray, SchemaOwner
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.contracts.semantic.foundation.refs import SchemaFieldRef

_SCHEMA_PREFIX = "#/schemas/"


def _schema_name(ref: str) -> str | None:
    name = ref.removeprefix(_SCHEMA_PREFIX)
    if name == ref or not name or "/" in name:
        return None
    return name


def _projected_field(
    ir: DryvIR,
    schema_name: str,
    field_name: str,
    seen: frozenset[str],
) -> SchemaField | None:
    schema = ir.schemas.get(schema_name)
    if schema is None or schema.projection is None:
        return None
    mapping = schema.projection.fields.get(field_name)
    if mapping is None:
        return None
    source_name = _schema_name(schema.projection.source.ref)
    if source_name is None or source_name in seen:
        return None
    source_field = effective_field(ir, source_name, mapping.source_field, seen | {schema_name})
    if source_field is None:
        return None

    updates: dict[str, object] = {}
    if mapping.optional is not None:
        updates["optional"] = True if mapping.optional else None
    if mapping.nullable is not None:
        updates["nullable"] = True if mapping.nullable else None
    if mapping.array is not None:
        updates["array"] = None if mapping.array is False else mapping.array
    return source_field.model_copy(update=updates)


def query_result_selection(
    ir: DryvIR, source: QueryResultSource
) -> tuple[str, dict[str, QuerySelection]]:
    from .query_paths import resolve_query_path

    query = ir.queries.get(source.query.ref.removeprefix("#/queries/"))
    if query is None:
        raise ValueError("query reference does not resolve")
    if isinstance(query, TransactionQuery):
        root = query.output.ref.removeprefix(_SCHEMA_PREFIX)
        for alias in source.selection_path:
            field = effective_field(ir, root, alias)
            if field is None or field.ref is None or field.kind != "schema":
                raise ValueError("transaction selection path requires a named schema field")
            root = field.ref.removeprefix(_SCHEMA_PREFIX)
        return root, {
            name: QueryFieldSelection(
                kind="field",
                column=QueryColumn(field=SchemaFieldRef(ref=f"#/schemas/{root}", field=name)),
            )
            for name, _ in effective_fields(ir, root)
        }
    root = query.root.ref.removeprefix(_SCHEMA_PREFIX)
    select = query.select
    for alias in source.selection_path:
        item = select.get(alias)
        if not isinstance(item, QueryRelatedSelection):
            raise ValueError(f"selection path {alias!r} must name a related selection")
        root = resolve_query_path(ir, root, item.path).schema
        select = item.select
    return root, select


def query_result_children(ir: DryvIR, source: QueryResultSource, alias: str) -> tuple[str, ...]:
    return tuple(
        name
        for name, schema in ir.schemas.items()
        if schema.from_query is not None
        and schema.from_query.query == source.query
        and schema.from_query.selection_path == [*source.selection_path, alias]
    )


def _query_field(ir: DryvIR, source: QueryResultSource, name: str) -> SchemaField | None:
    from .query_paths import resolve_query_column, resolve_query_path

    try:
        root, select = query_result_selection(ir, source)
        if isinstance(
            ir.queries.get(source.query.ref.removeprefix("#/queries/")), TransactionQuery
        ):
            return effective_field(ir, root, name)
        item = select.get(name)
        if isinstance(item, QueryFieldSelection):
            path, field = resolve_query_column(ir, root, item.column, allow_array=True)
            return SchemaField(
                kind="property",
                ref=field.ref,
                array=field.array,
                nullable=True if path.nullable or field.nullable or field.optional else None,
                policy=field.policy,
                sensitive=field.sensitive,
            )
        if isinstance(item, QueryExpressionSelection):
            return SchemaField(
                kind="schema" if item.value.ref.startswith("#/schemas/") else "property",
                ref=item.value.ref,
            )
        if isinstance(item, QueryCountSelection | QueryExistsSelection):
            return SchemaField(kind="property", ref=item.value.ref)
        if isinstance(item, QueryAggregateSelection):
            return SchemaField(kind="property", ref=item.value.ref, nullable=True)
        if isinstance(item, QueryRelatedSelection):
            path = resolve_query_path(ir, root, item.path)
            children = query_result_children(ir, source, name)
            if len(children) == 1:
                return SchemaField(
                    kind="schema",
                    ref=f"#/schemas/{children[0]}",
                    nullable=True if path.nullable and not path.many else None,
                    array=FieldArray() if path.many else None,
                )
    except ValueError:
        # Semantic validation reports the source error with the query's location.
        return None
    return None


def effective_field(
    ir: DryvIR,
    schema_name: str,
    field_name: str,
    seen: frozenset[str] = frozenset(),
) -> SchemaField | None:
    """One field as a Schema exposes it: local, then projected, then inherited."""

    if schema_name in seen:
        return None
    schema = ir.schemas.get(schema_name)
    if schema is None:
        return None

    local = schema.fields.get(field_name)
    if local is not None:
        return local

    if schema.from_query is not None:
        return _query_field(ir, schema.from_query, field_name)

    projected = _projected_field(ir, schema_name, field_name, seen)
    if projected is not None:
        return projected

    if schema.extends is None:
        return None
    parent = _schema_name(schema.extends.ref)
    if parent is None:
        return None
    return effective_field(ir, parent, field_name, seen | {schema_name})


def effective_field_names(
    ir: DryvIR,
    schema_name: str,
    seen: frozenset[str] = frozenset(),
) -> set[str]:
    """Every field name a Schema exposes, including projected and inherited ones."""

    if schema_name in seen:
        return set()
    schema = ir.schemas.get(schema_name)
    if schema is None:
        return set()

    names = set(schema.fields)
    if schema.from_query is not None:
        try:
            _, selection = query_result_selection(ir, schema.from_query)
        except ValueError:
            return set()
        return set(selection)
    if schema.projection is not None:
        names |= set(schema.projection.fields)
    if schema.extends is not None:
        parent = _schema_name(schema.extends.ref)
        if parent is not None:
            names |= effective_field_names(ir, parent, seen | {schema_name})
    return names


def effective_fields(ir: DryvIR, schema_name: str) -> tuple[tuple[str, SchemaField], ...]:
    """The effective field set of a Schema, ordered by field name."""

    resolved: list[tuple[str, SchemaField]] = []
    for name in sorted(effective_field_names(ir, schema_name)):
        field = effective_field(ir, schema_name, name)
        if field is not None:
            resolved.append((name, field))
    return tuple(resolved)


def ordered_effective_field_names(
    ir: DryvIR,
    schema_name: str,
    seen: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    """Every field name in authored order: inherited fields first, then local, then projected."""

    if schema_name in seen:
        return ()
    schema = ir.schemas.get(schema_name)
    if schema is None:
        return ()
    if schema.from_query is not None:
        return tuple(sorted(effective_field_names(ir, schema_name)))
    names: list[str] = []
    if schema.extends is not None:
        parent = _schema_name(schema.extends.ref)
        if parent is not None:
            names.extend(ordered_effective_field_names(ir, parent, seen | {schema_name}))
    if schema.field_order is not None:
        names.extend(schema.field_order)
    else:
        names.extend(sorted(schema.fields))
        if schema.projection is not None:
            names.extend(sorted(schema.projection.fields))
    return tuple(dict.fromkeys(names))


def ordered_effective_fields(ir: DryvIR, schema_name: str) -> tuple[tuple[str, SchemaField], ...]:
    """The effective fields in authored order (see `ordered_effective_field_names`)."""

    resolved: list[tuple[str, SchemaField]] = []
    for name in ordered_effective_field_names(ir, schema_name):
        field = effective_field(ir, schema_name, name)
        if field is not None:
            resolved.append((name, field))
    return tuple(resolved)


def rule_spatial_fields(
    ir: DryvIR,
    expression: ExpressionValue | ExpressionRef,
    seen: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    """The fields of the schema's own value that spatial functions in an expression read."""

    node = expression.root if isinstance(expression, ExpressionValue) else expression
    if isinstance(node, ExpressionRef):
        name = node.ref.removeprefix("#/expressions/")
        declaration = ir.expressions.get(name)
        if declaration is None or name in seen:
            return ()
        return rule_spatial_fields(ir, declaration.value, seen | {name})
    if isinstance(node, SpatialExpression):
        return (node.field,)
    children: list[ExpressionValue] = []
    for attribute in ("left", "right", "value", "operand"):
        child = getattr(node, attribute, None)
        if isinstance(child, ExpressionValue):
            children.append(child)
    values = getattr(node, "values", None)
    if isinstance(values, list):
        children.extend(item for item in values if isinstance(item, ExpressionValue))
    return tuple(field for child in children for field in rule_spatial_fields(ir, child, seen))


def rule_context_paths(
    ir: DryvIR,
    expression: ExpressionValue | ExpressionRef,
    seen: frozenset[str] = frozenset(),
) -> tuple[ContextExpression, ...]:
    """Every context access in an expression tree, following expression references."""

    node = expression.root if isinstance(expression, ExpressionValue) else expression
    if isinstance(node, ExpressionRef):
        name = node.ref.removeprefix("#/expressions/")
        declaration = ir.expressions.get(name)
        if declaration is None or name in seen:
            return ()
        return rule_context_paths(ir, declaration.value, seen | {name})
    if isinstance(node, ContextExpression):
        return (node,)
    children: list[ExpressionValue] = []
    for attribute in ("left", "right", "value", "operand"):
        child = getattr(node, attribute, None)
        if isinstance(child, ExpressionValue):
            children.append(child)
    values = getattr(node, "values", None)
    if isinstance(values, list):
        children.extend(item for item in values if isinstance(item, ExpressionValue))
    found: list[ContextExpression] = []
    for child in children:
        found.extend(rule_context_paths(ir, child, seen))
    return tuple(found)


def effective_invariants(
    ir: DryvIR,
    schema_name: str,
    seen: frozenset[str] = frozenset(),
) -> tuple[SchemaInvariant, ...]:
    """Invariants a Schema's values must satisfy: inherited, carried over, then local.

    ``extends`` inherits every parent invariant. A projection carries over a source invariant
    only when every field it references is projected under the same name; the rest are dropped.
    """

    if schema_name in seen:
        return ()
    schema = ir.schemas.get(schema_name)
    if schema is None:
        return ()
    inherited: list[SchemaInvariant] = []
    if schema.extends is not None:
        parent = _schema_name(schema.extends.ref)
        if parent is not None:
            inherited.extend(effective_invariants(ir, parent, seen | {schema_name}))
    if schema.projection is not None:
        source = _schema_name(schema.projection.source.ref)
        if source is not None:
            same_name = {
                name
                for name, mapping in schema.projection.fields.items()
                if mapping.source_field == name
            }
            for invariant in effective_invariants(ir, source, seen | {schema_name}):
                fields = {
                    access.path[0]
                    for access in rule_context_paths(ir, invariant.rule)
                    if access.context == "value" and access.path
                }
                if fields <= same_name:
                    inherited.append(invariant)
    local = list(schema.invariants or [])
    local_names = {item.name for item in local}
    return tuple([item for item in inherited if item.name not in local_names] + local)


def effective_storage_namespace(ir: DryvIR, schema_name: str) -> str | None:
    """The schema's own storage namespace, else the nearest one up its group chain."""

    schema = ir.schemas.get(schema_name)
    if schema is None:
        return None
    storage = None if schema.facets is None else schema.facets.storage
    if storage is not None and storage.namespace is not None:
        return storage.namespace
    group_name: str | None = schema.group.ref.removeprefix("#/groups/")
    visited: set[str] = set()
    while group_name is not None and group_name not in visited:
        visited.add(group_name)
        group = ir.groups.get(group_name)
        if group is None:
            return None
        if (
            group.facets is not None
            and group.facets.storage is not None
            and group.facets.storage.namespace is not None
        ):
            return group.facets.storage.namespace
        group_name = None if group.parent is None else group.parent.ref.removeprefix("#/groups/")
    return None


def effective_storage_store(ir: DryvIR, schema_name: str) -> str | None:
    """Resolve an entity's explicit store, then the nearest group default."""
    schema = ir.schemas.get(schema_name)
    if schema is None or schema.facets is None or schema.facets.storage is None:
        return None
    if schema.facets.storage.store is not None:
        return schema.facets.storage.store.ref.removeprefix("#/stores/")
    group_name: str | None = schema.group.ref.removeprefix("#/groups/")
    visited: set[str] = set()
    while group_name is not None and group_name not in visited:
        visited.add(group_name)
        group = ir.groups.get(group_name)
        if group is None:
            return None
        if (
            group.facets is not None
            and group.facets.storage is not None
            and group.facets.storage.store is not None
        ):
            return group.facets.storage.store.ref.removeprefix("#/stores/")
        group_name = None if group.parent is None else group.parent.ref.removeprefix("#/groups/")
    return None


def effective_owners(ir: DryvIR, schema_name: str) -> list[SchemaOwner]:
    """The schema's owner declaration, inherited from what it extends."""

    seen: set[str] = set()
    current: str | None = schema_name
    while current is not None and current not in seen:
        seen.add(current)
        schema = ir.schemas.get(current)
        if schema is None:
            return []
        if schema.owner:
            return schema.owner
        current = None if schema.extends is None else schema.extends.ref.removeprefix("#/schemas/")
    return []


@dataclass(frozen=True, slots=True)
class OwnerPath:
    """Where a record's owner is stored: the relations to follow, then the field to match."""

    through: list[QueryRelation]
    schema: str
    owners: list[SchemaOwner]


def owner_path(ir: DryvIR, schema_name: str) -> OwnerPath | None:
    """None when the schema is unowned or its ownership does not end at a policy value."""

    through: list[QueryRelation] = []
    seen: set[str] = set()
    current = schema_name
    while current not in seen:
        seen.add(current)
        owners = effective_owners(ir, current)
        if not owners:
            return None
        if all(item.policy is not None for item in owners):
            return OwnerPath(through, current, owners)
        if len(owners) != 1:
            return None
        owner = owners[0]
        field = effective_field(ir, current, owner.field)
        if field is None or field.relation is None:
            return None
        through.append(
            QueryRelation(
                field=SchemaFieldRef(ref=f"{_SCHEMA_PREFIX}{current}", field=owner.field),
                direction="forward",
            )
        )
        current = field.relation.target.ref.removeprefix(_SCHEMA_PREFIX)
    return None


def soft_delete_marker(ir: DryvIR, schema_name: str) -> str | None:
    """The deletion marker a schema declares or inherits."""

    name: str | None = schema_name
    seen: set[str] = set()
    while name is not None and name not in seen and (schema := ir.schemas.get(name)) is not None:
        if schema.soft_delete is not None:
            return schema.soft_delete
        seen.add(name)
        name = None if schema.extends is None else schema.extends.ref.removeprefix("#/schemas/")
    return None


def reusable_projection(ir: DryvIR, name: str) -> bool:
    """Only reuse a declared source. Unrelated nominal schemas never qualify."""
    schema = ir.schemas[name]
    projection = schema.projection
    if not projection or projection.policies or schema.fields or schema.extends:
        return False
    parent = _schema_name(projection.source.ref)
    if not parent or parent == name or parent not in ir.schemas:
        return False
    source = ir.schemas[parent]
    if source.abstract or source.group != schema.group or source.role != schema.role:
        return False
    if any(key != mapping.source_field for key, mapping in projection.fields.items()):
        return False
    return (
        source.unknown_properties == schema.unknown_properties
        and source.facets == schema.facets
        and source.views == schema.views
        and effective_owners(ir, name) == effective_owners(ir, parent)
        and ordered_effective_fields(ir, name) == ordered_effective_fields(ir, parent)
        and effective_invariants(ir, name) == effective_invariants(ir, parent)
    )
