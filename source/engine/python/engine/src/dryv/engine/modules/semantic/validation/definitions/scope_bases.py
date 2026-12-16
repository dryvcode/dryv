"""Group and feature bases: one abstract parent, no cycles, no members in a base."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.scope_bases import _name
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

MAX_DEPTH = 16


def walk_parents(
    items: Mapping[str, Any],
    registry: str,
    kind: str,
    resolve: Callable[[str], str | None] | None = None,
) -> list[RuntimeIRDiagnostic]:
    """One abstract parent of the same kind, no cycle, bounded depth; any base-carrying registry."""
    name_of = resolve or (lambda ref: _name(ref, registry))
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name in sorted(items):
        seen = [name]
        current = name
        while items[current].extends is not None:
            ref = items[current].extends.ref
            parent = name_of(ref)
            path = _child(f"#/{registry}", current, "extends")
            if parent is None or parent not in items:
                diagnostics.append(
                    _error(
                        f"ir.{kind}.unresolved_parent",
                        f"{kind} parent {ref!r} does not resolve",
                        path,
                    )
                )
                break
            if parent in seen:
                diagnostics.append(
                    _error(
                        f"ir.{kind}.inheritance_cycle", f"{kind} inheritance contains a cycle", path
                    )
                )
                break
            if not items[parent].abstract:
                diagnostics.append(
                    _error(
                        f"ir.{kind}.parent_concrete",
                        f"{kind} parent {parent!r} is not abstract; only an abstract {kind} is a parent",
                        path,
                    )
                )
                break
            seen.append(parent)
            current = parent
            if len(seen) > MAX_DEPTH:
                diagnostics.append(
                    _error(
                        f"ir.{kind}.inheritance_depth_exceeded",
                        f"{kind} inheritance is too deep",
                        path,
                    )
                )
                break
    return diagnostics


def validate_scope_bases(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics = [
        *walk_parents(ir.groups, "groups", "group"),
        *walk_parents(ir.features, "features", "feature"),
    ]
    abstract_groups = {f"#/groups/{n}" for n, g in ir.groups.items() if g.abstract}
    abstract_features = {f"#/features/{n}" for n, f in ir.features.items() if f.abstract}
    for registry in (
        ir.schemas,
        ir.queries,
        ir.policies,
        ir.failures,
        ir.events,
        ir.operations,
        ir.workflows,
        ir.views,
        ir.features,
    ):
        for name, item in registry.items():
            group = getattr(item, "group", None)
            feature = getattr(item, "feature", None)
            if group is not None and group.ref in abstract_groups:
                diagnostics.append(
                    _error(
                        "ir.group.base_member",
                        f"{name!r} is in abstract group {group.ref!r}",
                        _child("#", name),
                    )
                )
            if feature is not None and feature.ref in abstract_features:
                diagnostics.append(
                    _error(
                        "ir.feature.base_member",
                        f"{name!r} is in abstract feature {feature.ref!r}",
                        _child("#", name),
                    )
                )
    for name, group_item in ir.groups.items():
        parent = group_item.parent
        if parent is not None and parent.ref in abstract_groups:
            diagnostics.append(
                _error(
                    "ir.group.base_member",
                    f"{name!r} nests in abstract group {parent.ref!r}",
                    _child("#/groups", name, "parent"),
                )
            )
    return diagnostics
