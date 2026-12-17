"""Bound a schema's storage view to the portable subset of its read query."""

from __future__ import annotations

import re
from dataclasses import dataclass

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryFieldSelection,
    QueryNullCheck,
    leaf_conditions,
)
from dryv.engine.contracts.semantic.definitions.schemas import StorageView
from dryv.engine.modules.semantic.schemas import effective_storage_namespace


@dataclass(frozen=True, slots=True)
class ViewColumn:
    name: str
    field: str


@dataclass(frozen=True, slots=True)
class ViewPredicate:
    field: str
    is_null: bool


@dataclass(frozen=True, slots=True)
class ResolvedStorageView:
    name: str
    namespace: str
    source_namespace: str
    source_table: str
    columns: tuple[ViewColumn, ...]
    where: ViewPredicate | None
    materialized: bool


def storage_view(ir: DryvIR, schema_name: str, name: str, view: StorageView) -> ResolvedStorageView:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        raise ValueError(
            "view names must start with a letter and use only letters, digits and underscores"
        )
    schema = ir.schemas[schema_name]
    storage = None if schema.facets is None else schema.facets.storage
    namespace = effective_storage_namespace(ir, schema_name)
    if schema.abstract or storage is None or storage.name is None or namespace is None:
        raise ValueError("views require a concrete schema with a named storage table and namespace")

    query = ir.queries.get(view.query.ref.removeprefix("#/queries/"))
    if not isinstance(query, Query) or query.root.ref != f"#/schemas/{schema_name}":
        raise ValueError("view queries must be rooted in their owning schema")
    from dryv.engine.modules.semantic.validation.definitions.queries import (
        _validate_column_policy,
        _validate_query_policies,
    )

    _validate_query_policies(ir, schema_name, query.select, set())
    for leaf in leaf_conditions(query.where):
        _validate_column_policy(ir, schema_name, leaf.column, set())
    if (
        query.parameters
        or (query.page is not None or query.pages is not None)
        or query.order
        or query.rules
    ):
        raise ValueError("view queries cannot use parameters, ordering or pagination")
    columns: list[ViewColumn] = []
    for alias, selection in sorted(query.select.items()):
        if not isinstance(selection, QueryFieldSelection) or selection.column.path:
            raise ValueError("view queries must select direct fields of their owning schema")
        columns.append(ViewColumn(alias, selection.column.field.field))
    where = None
    if query.where:
        predicate = query.where[0]
        if not isinstance(predicate, QueryNullCheck) or (
            len(query.where) != 1 or predicate.column.path
        ):
            raise ValueError("view queries may include a single direct null check")
        where = ViewPredicate(predicate.column.field.field, predicate.is_null)
    return ResolvedStorageView(
        name=name,
        namespace=view.namespace or namespace,
        source_namespace=namespace,
        source_table=storage.name,
        materialized=bool(view.materialized),
        columns=tuple(columns),
        where=where,
    )


def validate_storage_view(ir: DryvIR, schema_name: str, name: str, view: StorageView) -> None:
    """Portable view identity and boundaries; target capabilities validate its read body."""
    if view.lifecycle == "migrations":
        storage_view(ir, schema_name, name, view)
        return
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        raise ValueError("view names require a portable identifier")
    schema = ir.schemas[schema_name]
    storage = None if schema.facets is None else schema.facets.storage
    if (
        schema.abstract
        or storage is None
        or storage.name is None
        or effective_storage_namespace(ir, schema_name) is None
    ):
        raise ValueError("views require a concrete named stored schema and namespace")
    query = ir.queries.get(view.query.ref.removeprefix("#/queries/"))
    if not isinstance(query, Query) or query.root.ref != f"#/schemas/{schema_name}":
        raise ValueError("view queries must be read queries rooted in their owning schema")
    from dryv.engine.modules.semantic.validation.definitions.queries import (
        _validate_column_policy,
        _validate_query_policies,
    )

    _validate_query_policies(ir, schema_name, query.select, set())
    for leaf in leaf_conditions(query.where):
        _validate_column_policy(ir, schema_name, leaf.column, set())
    if query.parameters or (query.page is not None or query.pages is not None) or query.order:
        raise ValueError("view queries cannot use parameters, ordering or pagination")
