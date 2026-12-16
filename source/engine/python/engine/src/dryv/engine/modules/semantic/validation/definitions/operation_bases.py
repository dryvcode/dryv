"""Operation bases: one abstract parent per operation, no cycles, no body in a base."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.common import _child, _error, _registry_name
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

MAX_OPERATION_INHERITANCE_DEPTH = 16


def validate_operation_bases(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name in sorted(ir.operations):
        operation = ir.operations[name]
        path = _child("#/operations", name)
        if operation.abstract:
            for word, present in (
                ("input", operation.input is not None),
                ("output", operation.output is not None),
                ("query", operation.query is not None),
                ("mutation", operation.mutation is not None),
                ("effects", operation.effects is not None),
                ("http", operation.facets.http is not None),
                ("websocket", operation.facets.websocket is not None),
                ("rpc", operation.facets.rpc is not None),
                ("schedule", operation.facets.schedule is not None),
            ):
                if present:
                    diagnostics.append(
                        _error(
                            "ir.operation.base_body",
                            f"abstract operation {name!r} carries {word}; a base carries "
                            "policies, failures, execution and metadata, and the child writes "
                            "its input, output and route",
                            _child(path, word),
                        )
                    )
        if operation.extends is None:
            continue
        seen = [name]
        current = name
        while True:
            parent_ref = ir.operations[current].extends
            if parent_ref is None:
                break
            parent = _registry_name(parent_ref.ref, "operations")
            if parent is None or parent not in ir.operations:
                diagnostics.append(
                    _error(
                        "ir.operation.unresolved_parent",
                        f"operation parent {parent_ref.ref!r} does not resolve",
                        _child("#/operations", current, "extends"),
                    )
                )
                break
            if parent in seen:
                diagnostics.append(
                    _error(
                        "ir.operation.inheritance_cycle",
                        "operation inheritance contains a cycle",
                        _child(path, "extends"),
                    )
                )
                break
            if not ir.operations[parent].abstract:
                diagnostics.append(
                    _error(
                        "ir.operation.parent_concrete",
                        f"operation parent {parent!r} is not abstract; only an abstract "
                        "operation is a parent",
                        _child("#/operations", current, "extends"),
                    )
                )
                break
            seen.append(parent)
            current = parent
            if len(seen) > MAX_OPERATION_INHERITANCE_DEPTH:
                diagnostics.append(
                    _error(
                        "ir.operation.inheritance_depth_exceeded",
                        f"operation inheritance is deeper than {MAX_OPERATION_INHERITANCE_DEPTH}",
                        _child(path, "extends"),
                    )
                )
                break
    return diagnostics
