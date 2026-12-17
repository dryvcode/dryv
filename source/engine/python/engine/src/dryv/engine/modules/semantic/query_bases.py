"""Read bases: one abstract parent per read, resolved once into the effective reads.

A base has the same root as its children and supplies parameters, rules, filters, order and paging.
In the effective view a child has the base's parameters (its own win by name), rules and filters
added to its own, takes the closest order, paging, search, grouping and `distinct`, and adds up tags,
roles and notes. An abstract read has no effective form and cannot be bound or selected from.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.contracts.semantic.foundation.roles import merge_roles


def query_name(ref: str) -> str | None:
    prefix = "#/queries/"
    rest = ref[len(prefix) :]
    return rest if ref.startswith(prefix) and "/" not in rest else None


def reads(ir: DryvIR) -> dict[str, Query]:
    return {name: item for name, item in ir.queries.items() if isinstance(item, Query)}


def query_lineage(items: Mapping[str, Query], name: str) -> list[str]:
    """Names from the nearest parent to the root; stops at a link that does not resolve."""
    chain: list[str] = []
    current = items.get(name)
    while current is not None and current.extends is not None:
        parent = query_name(current.extends.ref)
        if parent is None or parent in chain or parent == name or parent not in items:
            break
        chain.append(parent)
        current = items[parent]
    return chain


def _add(base: list[Any] | None, child: list[Any] | None) -> list[Any]:
    merged: list[Any] = []
    for item in (*(base or []), *(child or [])):
        if item not in merged:
            merged.append(item)
    return merged


def _merge(base: Query, child: Query) -> Query:
    update: dict[str, Any] = {
        "parameters": {**base.parameters, **child.parameters},
        "rules": _add(base.rules, child.rules),
        "where": _add(base.where, child.where),
        "order": child.order or base.order,
        "page": child.page if child.page is not None else base.page,
        "keyset": child.keyset if child.keyset is not None else base.keyset,
        "pages": child.pages if child.pages is not None else base.pages,
        "most": child.most if child.most is not None else base.most,
        "dynamic": child.dynamic if child.dynamic is not None else base.dynamic,
        "full_text": child.full_text if child.full_text is not None else base.full_text,
        "group_by": child.group_by if child.group_by is not None else base.group_by,
        "distinct": child.distinct or base.distinct,
        "include_deleted": child.include_deleted or base.include_deleted,
        "tags": sorted(_add(base.tags, child.tags)) or None,
        "roles": merge_roles(base.roles, child.roles),
        "notes": _add(base.notes, child.notes) or None,
        "feature": child.feature if child.feature is not None else base.feature,
    }
    return child.model_copy(update=update)


def resolve_query_bases(ir: DryvIR) -> DryvIR:
    """The IR whose reads are the effective, concrete ones; the lineage stays in `extends`."""
    items = reads(ir)
    if not any(item.extends is not None or item.abstract for item in items.values()):
        return ir
    effective: dict[str, Query | TransactionQuery] = {}
    for name, query in ir.queries.items():
        if not isinstance(query, Query):
            effective[name] = query
            continue
        if query.abstract:
            continue
        merged = query
        for parent in query_lineage(items, name):
            merged = _merge(items[parent], merged)
        effective[name] = merged
    return ir.model_copy(update={"queries": effective})
