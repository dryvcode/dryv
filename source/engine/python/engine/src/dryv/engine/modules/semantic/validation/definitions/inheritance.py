"""Bound inheritance graphs before any recursive effective-schema processing."""

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.common import _child, _error, _registry_name
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

MAX_SCHEMA_INHERITANCE_DEPTH = 64


def validate_inheritance_graph(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    """Resolve each parent edge iteratively; None caches an already invalid ancestor path."""
    diagnostics: list[RuntimeIRDiagnostic] = []
    depths: dict[str, int | None] = {}
    for start in sorted(ir.schemas):
        if start in depths:
            continue
        chain: list[str] = []
        positions: dict[str, int] = {}
        current: str | None = start
        depth: int | None = 0
        while current is not None:
            if current in depths:
                depth = depths[current]
                break
            if current in positions:
                for member in chain[positions[current] :]:
                    diagnostics.append(
                        _error(
                            "ir.schema.inheritance_cycle",
                            "schema inheritance contains a cycle",
                            _child("#/schemas", member, "extends"),
                        )
                    )
                depth = None
                break
            positions[current] = len(chain)
            chain.append(current)
            schema = ir.schemas[current]
            if schema.extends is None:
                break
            parent = _registry_name(schema.extends.ref, "schemas")
            if parent is None or parent not in ir.schemas:
                diagnostics.append(
                    _error(
                        "ir.schema.unresolved_parent",
                        f"schema parent {schema.extends.ref!r} does not resolve",
                        _child("#/schemas", current, "extends"),
                    )
                )
                depth = None
                break
            current = parent
        for member in reversed(chain):
            if depth is not None:
                depth += 1
                if depth > MAX_SCHEMA_INHERITANCE_DEPTH:
                    diagnostics.append(
                        _error(
                            "ir.schema.inheritance_depth_exceeded",
                            f"schema inheritance depth {depth} exceeds the maximum of "
                            f"{MAX_SCHEMA_INHERITANCE_DEPTH} authored levels",
                            _child("#/schemas", member, "extends"),
                        )
                    )
            depths[member] = depth
    return diagnostics
