from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.foundation.naming import validate_name_part
from dryv.engine.modules.semantic.validation.common import _child, _error, _registry_name, _require
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _validate_groups(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []

    for name, group in ir.groups.items():
        path = _child("#/groups", name)
        try:
            validate_name_part(name, kind="group")
        except ValueError as exc:
            diagnostics.append(_error("ir.group.invalid_name", str(exc), path))

        if group.parent is not None:
            parent_name = _registry_name(group.parent.ref, "groups")
            if parent_name == name:
                diagnostics.append(
                    _error(
                        "ir.group.self_parent",
                        "group cannot be its own parent",
                        _child(path, "parent"),
                    )
                )
            diagnostics.extend(
                _require(
                    group.parent,
                    ir.groups,
                    registry_name="groups",
                    kind="group",
                    code="ir.group.unresolved_reference",
                    path=_child(path, "parent"),
                )
            )

        for index, policy in enumerate(group.policies):
            diagnostics.extend(
                _require(
                    policy,
                    ir.policies,
                    registry_name="policies",
                    kind="policy",
                    code="ir.policy.unresolved_reference",
                    path=_child(path, "policies", str(index)),
                )
            )

    reported: set[frozenset[str]] = set()
    for start in ir.groups:
        chain: list[str] = []
        current = start
        while current in ir.groups:
            if current in chain:
                cycle = chain[chain.index(current) :]
                marker = frozenset(cycle)
                if marker not in reported:
                    reported.add(marker)
                    diagnostics.append(
                        _error(
                            "ir.group.cycle",
                            "group hierarchy contains a cycle: " + " -> ".join([*cycle, current]),
                            _child("#/groups", current, "parent"),
                        )
                    )
                break
            chain.append(current)
            parent = ir.groups[current].parent
            if parent is None:
                break
            parent_name = _registry_name(parent.ref, "groups")
            if parent_name is None or parent_name not in ir.groups:
                break
            current = parent_name

    return diagnostics
