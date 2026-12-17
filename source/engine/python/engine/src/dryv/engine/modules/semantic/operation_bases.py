"""Operation bases: one parent per operation, resolved once into the effective operations.

The IR keeps `extends` and `abstract`. The effective view merges a base into each child: single
settings take the closest value, policies, failures, events, checks and rate limits add up, tags
and notes add up. An abstract operation has no effective form: it has no route and cannot be
called or generated.
"""

from __future__ import annotations

from typing import Any

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.foundation.roles import merge_roles


def parent_name(ref: str) -> str | None:
    """`#/operations/Name` as `Name`."""
    prefix = "#/operations/"
    return ref[len(prefix) :] if ref.startswith(prefix) and "/" not in ref[len(prefix) :] else None


def operation_lineage(ir: DryvIR, name: str) -> list[str]:
    """The names from the nearest parent to the root, or fewer when a link does not resolve."""
    chain: list[str] = []
    current = ir.operations.get(name)
    while current is not None and current.extends is not None:
        parent = parent_name(current.extends.ref)
        if parent is None or parent in chain or parent == name or parent not in ir.operations:
            break
        chain.append(parent)
        current = ir.operations[parent]
    return chain


def _merge_lists(base: list[Any] | None, child: list[Any] | None) -> list[Any] | None:
    merged: list[Any] = []
    for item in (*(base or []), *(child or [])):
        if item not in merged:
            merged.append(item)
    return merged or None


def _closest(base: Any, child: Any, default: Any) -> Any:
    return base if child == default else child


def merge_operation(base: Operation, child: Operation) -> Operation:
    """The child with the base's inheritable parts added underneath."""
    access = child.access.model_copy(
        update={
            "authenticated": base.access.authenticated
            if child.access.authenticated is None
            else child.access.authenticated,
            "policies": _merge_lists(base.access.policies, child.access.policies) or [],
        }
    )
    execution_fields: dict[str, Any] = {}
    default_execution = type(child.execution)()
    for field in type(child.execution).model_fields:
        base_value = getattr(base.execution, field)
        child_value = getattr(child.execution, field)
        if field in {"rate_limits", "invalidates"}:
            execution_fields[field] = _merge_lists(base_value, child_value) or []
        else:
            execution_fields[field] = _closest(
                base_value, child_value, getattr(default_execution, field)
            )
    update: dict[str, Any] = {
        "access": access,
        "execution": child.execution.model_copy(update=execution_fields),
        "failures": _merge_lists(base.failures, child.failures) or [],
        "emits": _merge_lists(base.emits, child.emits) or [],
        "emissions": _merge_lists(base.emissions, child.emissions) or [],
        "checks": _merge_lists(base.checks, child.checks) or [],
        "database_failures": _merge_lists(base.database_failures, child.database_failures) or [],
        "tags": _merge_lists(base.tags, child.tags),
        "notes": _merge_lists(base.notes, child.notes),
        "roles": merge_roles(base.roles, child.roles),
        "role": child.role if child.role is not None else base.role,
        "description": child.description if child.description is not None else base.description,
        "scope": child.scope if child.scope is not None else base.scope,
        "feature": child.feature if child.feature is not None else base.feature,
    }
    for key in ("tags", "roles"):
        if update[key] is not None:
            update[key] = sorted(update[key])
    return child.model_copy(update=update)


def resolve_operation_bases(ir: DryvIR) -> DryvIR:
    """The IR whose operations are the effective, concrete ones; the lineage stays in `extends`."""
    if not any(item.extends is not None or item.abstract for item in ir.operations.values()):
        return ir
    effective: dict[str, Operation] = {}
    for name, operation in ir.operations.items():
        if operation.abstract:
            continue
        merged = operation
        for parent in operation_lineage(ir, name):
            merged = merge_operation(ir.operations[parent], merged)
        effective[name] = merged
    return ir.model_copy(update={"operations": effective})
