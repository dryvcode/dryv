"""Resolve every kind of base once: reads, operations, then groups and features."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.operation_bases import operation_lineage, resolve_operation_bases
from dryv.engine.modules.semantic.query_bases import resolve_query_bases
from dryv.engine.modules.semantic.scope_bases import lineage, resolve_scope_bases


def resolve_bases(ir: DryvIR) -> DryvIR:
    """The effective IR that validation, planning and the generation context read."""
    return resolve_scope_bases(resolve_operation_bases(resolve_query_bases(ir)))


def base_lineage(ir: DryvIR) -> dict[str, tuple[str, ...]]:
    """Parent refs, nearest first, of every operation, group and feature that extends a base."""
    result: dict[str, tuple[str, ...]] = {}
    for name in ir.operations:
        if chain := operation_lineage(ir, name):
            result[f"#/operations/{name}"] = tuple(f"#/operations/{item}" for item in chain)
    for name in ir.groups:
        if chain := lineage(ir.groups, name, "groups"):
            result[f"#/groups/{name}"] = tuple(f"#/groups/{item}" for item in chain)
    for name in ir.features:
        if chain := lineage(ir.features, name, "features"):
            result[f"#/features/{name}"] = tuple(f"#/features/{item}" for item in chain)
    return result
