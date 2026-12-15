from __future__ import annotations

from collections.abc import Iterable

from dryv.engine.contracts.semantic import (
    DryvIR,
    Policy,
    ReferenceTypeExpression,
    TypeExpression,
)
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.contracts.semantic.foundation.naming import split_qualified_name
from dryv.engine.modules.semantic.operations import operation_input_fields, policy_includers
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _reference_kind,
    _registry_name,
)
from dryv.engine.modules.semantic.validation.common.expressions import (
    _result_from_type,
    validate_expression_result,
)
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


_READ_ROLES = frozenset({"detail", "list", "search", "validate"})


def _is_boolean(ir: DryvIR, ref: str) -> bool:
    expression = TypeExpression(root=ReferenceTypeExpression(ref=ref))
    if not ref.startswith("#/schemas/"):
        return _result_from_type(ir, expression).kind == "boolean"
    fields = effective_fields(ir, ref.removeprefix("#/schemas/"))
    if len(fields) != 1 or fields[0][1].array:
        return False
    target = fields[0][1].ref
    return target is not None and not target.startswith("#/schemas/") and _is_boolean(ir, target)


def _validate_inclusion(
    ir: DryvIR, name: str, policy: Policy, path: str
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for index, included in enumerate(policy.includes or []):
        if included.ref.removeprefix("#/policies/") not in ir.policies:
            diagnostics.append(
                _error(
                    "ir.policy.unresolved_reference",
                    f"included policy {included.ref!r} does not resolve",
                    _child(path, "includes", str(index)),
                )
            )
    reference = f"#/policies/{name}"
    pending = [item.ref for item in policy.includes or []]
    seen: set[str] = set()
    while pending:
        current = pending.pop()
        if current == reference:
            diagnostics.append(
                _error(
                    "ir.policy.inclusion_cycle",
                    "a policy cannot include itself, directly or through another",
                    _child(path, "includes"),
                )
            )
            break
        if current in seen:
            continue
        seen.add(current)
        target = ir.policies.get(current.removeprefix("#/policies/"))
        if target is not None:
            pending.extend(item.ref for item in target.includes or [])
    return diagnostics


def _validate_decider(ir: DryvIR, ref: str, path: str) -> list[RuntimeIRDiagnostic]:
    operation = ir.operations.get(ref.removeprefix("#/operations/"))
    if operation is None:
        return [
            _error("ir.policy.unresolved_reference", f"operation {ref!r} does not resolve", path)
        ]
    query = (
        None
        if operation.query is None
        else ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
    )
    diagnostics: list[RuntimeIRDiagnostic] = []
    if (
        (operation.role not in _READ_ROLES and query is None)
        or operation.mutation is not None
        or operation.emits
        or operation.emissions
        or operation.effects is not None
        or (isinstance(query, TransactionQuery) and not query.read_only)
    ):
        diagnostics.append(
            _error(
                "ir.policy.decider_not_read_only",
                "a deciding operation must be a read with no writes, events or effects",
                path,
            )
        )
    if operation.output is None or not _is_boolean(ir, operation.output.value.ref):
        diagnostics.append(
            _error(
                "ir.policy.decider_output_invalid",
                "a deciding operation must answer with one boolean",
                path,
            )
        )
    return diagnostics


def _required_policies(ir: DryvIR, refs: Iterable[str]) -> set[str]:
    """The policies an evaluation of these may run: themselves and whatever includes them."""

    return {item for ref in refs for item in (ref, *policy_includers(ir, ref))}


def _validate_policy_decisions(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    """Every deciding operation can be called from every operation it guards, without a cycle."""

    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, operation in ir.operations.items():
        path = _child("#/operations", name, "access", "policies")
        guarded = {
            item.name: item.value.ref
            for item in operation_input_fields(ir, operation)
            if item.value is not None
        }
        pending = list(
            _required_policies(ir, (item.ref for item in operation.access.policy_refs()))
        )
        seen: set[str] = set()
        while pending:
            reference = pending.pop()
            if reference in seen:
                continue
            seen.add(reference)
            policy = ir.policies.get(reference.removeprefix("#/policies/"))
            if policy is None or policy.decides is None:
                continue
            decider = ir.operations.get(policy.decides.ref.removeprefix("#/operations/"))
            if decider is None:
                continue
            trusted = {
                key: value.ref
                for key, value in (
                    (policy.context.requires if policy.context else None) or {}
                ).items()
            }
            for field in operation_input_fields(ir, decider):
                source = trusted.get(field.name, guarded.get(field.name))
                if field.value is None or source != field.value.ref:
                    diagnostics.append(
                        _error(
                            "ir.policy.decision_input_missing",
                            f"{reference} decides with input {field.name!r}, which neither its "
                            "required context nor this operation supplies with the same type",
                            path,
                        )
                    )
            nested = _required_policies(ir, (item.ref for item in decider.access.policy_refs()))
            if reference in nested:
                diagnostics.append(
                    _error(
                        "ir.policy.decision_cycle",
                        f"deciding {reference} requires {reference}",
                        path,
                    )
                )
            pending.extend(nested)
    return diagnostics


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

        ways = sum(value is not None for value in (policy.rule, policy.decides, policy.custom))
        if ways > 1:
            diagnostics.append(
                _error(
                    "ir.policy.multiple_decisions",
                    "a policy is decided by one of rule, decides or custom",
                    path,
                )
            )
        if ways == 0 and not provides:
            diagnostics.append(
                _error(
                    "ir.policy.empty",
                    "a policy must be decided by a rule, an operation or custom logic",
                    path,
                )
            )
        diagnostics.extend(_validate_inclusion(ir, name, policy, path))
        if policy.decides is not None:
            diagnostics.extend(_validate_decider(ir, policy.decides.ref, _child(path, "decides")))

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
    return diagnostics + _validate_policy_decisions(ir)
