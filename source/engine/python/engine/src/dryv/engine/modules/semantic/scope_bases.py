"""Group and feature bases: one abstract parent, resolved once into effective scopes.

A base carries policies, facets, tags, roles and notes and owns no declarations. In the effective
view a child has its base's policies, tags, roles and notes added to its own, the closest
description and facets win, and abstract scopes are gone.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.composition.application import Feature
from dryv.engine.contracts.semantic.foundation.groups import Group
from dryv.engine.contracts.semantic.foundation.roles import merge_roles

S = TypeVar("S", Group, Feature)


def _name(ref: str, registry: str) -> str | None:
    prefix = f"#/{registry}/"
    rest = ref[len(prefix) :]
    return rest if ref.startswith(prefix) and "/" not in rest else None


def lineage(items: Mapping[str, S], name: str, registry: str) -> list[str]:
    """Names from the nearest parent to the root; stops at a link that does not resolve."""
    chain: list[str] = []
    current = items.get(name)
    while current is not None and current.extends is not None:
        parent = _name(current.extends.ref, registry)
        if parent is None or parent in chain or parent == name or parent not in items:
            break
        chain.append(parent)
        current = items[parent]
    return chain


def _add(base: list[Any] | None, child: list[Any] | None) -> list[Any] | None:
    merged: list[Any] = []
    for item in (*(base or []), *(child or [])):
        if item not in merged:
            merged.append(item)
    return merged or None


def _merge(base: S, child: S) -> S:
    update: dict[str, Any] = {
        "tags": _add(base.tags, child.tags),
        "roles": merge_roles(base.roles, child.roles),
        "notes": _add(base.notes, child.notes),
        "description": child.description if child.description is not None else base.description,
    }
    for key in ("tags", "roles"):
        if update[key] is not None:
            update[key] = sorted(update[key])
    if isinstance(base, Group) and isinstance(child, Group):
        update["policies"] = _add(base.policies, child.policies) or []
        update["facets"] = child.facets if child.facets is not None else base.facets
    return child.model_copy(update=update)


def _resolved(items: dict[str, S], registry: str) -> dict[str, S]:
    result: dict[str, S] = {}
    for name, item in items.items():
        if item.abstract:
            continue
        merged = item
        for parent in lineage(items, name, registry):
            merged = _merge(items[parent], merged)
        result[name] = merged
    return result


def resolve_scope_bases(ir: DryvIR) -> DryvIR:
    if not any(
        item.extends is not None or item.abstract for item in ir.groups.values()
    ) and not any(item.extends is not None or item.abstract for item in ir.features.values()):
        return ir
    groups = _resolved(ir.groups, "groups")
    applications = {
        name: application.model_copy(
            update={
                "groups": [
                    item for item in application.groups if _name(item.ref, "groups") in groups
                ]
            }
        )
        for name, application in ir.applications.items()
    }
    return ir.model_copy(
        update={
            "groups": groups,
            "features": _resolved(ir.features, "features"),
            "applications": applications,
        }
    )
