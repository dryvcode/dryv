from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, ReferenceTypeExpression, TypeExpression
from dryv.engine.contracts.semantic.foundation.naming import split_qualified_name
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _reference_kind,
    _registry_name,
)
from dryv.engine.modules.semantic.validation.common.expressions import validate_expression_result
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _value_ref_exists(ir: DryvIR, ref: str) -> bool:
    target = _reference_kind(ref)
    if target is None:
        return False
    kind, name = target
    if kind == "schema":
        return name in ir.schemas
    if kind == "primitive":
        return name in ir.properties.primitives
    if kind == "enum":
        return name in ir.properties.enums
    if kind == "composite":
        return name in ir.properties.composites
    if kind == "literal":
        return name in ir.properties.literals
    if kind == "union":
        return name in ir.properties.unions
    if kind == "record":
        return name in ir.properties.records
    if kind == "tuple":
        return name in ir.properties.tuples
    if kind == "generic":
        return name in ir.properties.generics
    if kind == "temporal":
        return name in ir.properties.temporal
    return False


def _validate_policies(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, policy in ir.policies.items():
        path = _child("#/policies", name)
        try:
            group_name, _ = split_qualified_name(name)
        except ValueError as exc:
            diagnostics.append(_error("ir.policy.invalid_name", str(exc), path))
            group_name = None
        else:
            if group_name not in ir.groups:
                diagnostics.append(
                    _error(
                        "ir.policy.group_unresolved",
                        f"policy group {group_name!r} is not declared",
                        path,
                    )
                )

        if policy.group is not None and group_name is not None:
            declared_group = _registry_name(policy.group.ref, "groups")
            if declared_group != group_name:
                diagnostics.append(
                    _error(
                        "ir.policy.group_mismatch",
                        "policy qualified identity must agree with its group reference",
                        _child(path, "group"),
                    )
                )

        contexts: dict[str, TypeExpression] = {}
        requires = (
            {}
            if policy.context is None or policy.context.requires is None
            else policy.context.requires
        )
        provides = (
            {}
            if policy.context is None or policy.context.provides is None
            else policy.context.provides
        )
        for section_name, entries in (("requires", requires), ("provides", provides)):
            for context_name, reference in entries.items():
                context_path = _child(path, "context", section_name, context_name)
                if not context_name:
                    diagnostics.append(
                        _error(
                            "ir.policy.context_name_invalid",
                            "policy context names must not be empty",
                            context_path,
                        )
                    )
                if not _value_ref_exists(ir, reference.ref):
                    diagnostics.append(
                        _error(
                            "ir.policy.context_unresolved",
                            f"policy context reference {reference.ref!r} does not resolve",
                            context_path,
                        )
                    )
                if section_name == "requires":
                    contexts[context_name] = TypeExpression(
                        root=ReferenceTypeExpression(ref=reference.ref)
                    )

        if policy.rule is not None:
            diagnostics.extend(
                validate_expression_result(
                    ir,
                    policy.rule,
                    contexts=contexts,
                    expected="boolean",
                    path=_child(path, "rule"),
                    code="ir.policy.rule_type_mismatch",
                    message="policy rule expression must resolve to boolean",
                )
            )
    return diagnostics
