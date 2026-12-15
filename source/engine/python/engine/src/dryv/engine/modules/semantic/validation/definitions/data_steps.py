"""Each data step passes the ownership, field and failure checks of an ordinary operation."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.transactions import (
    DATA_STEPS,
    TransactionQuery,
    TransactionStep,
    TransactionValue,
)
from dryv.engine.modules.semantic.data_steps import step_mutation
from dryv.engine.modules.semantic.operations import guaranteed_policies
from dryv.engine.modules.semantic.schemas import effective_fields, soft_delete_marker
from dryv.engine.modules.semantic.transactions import data_steps
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .operation_scope import validate_operation_scope
from .ownership import validate_ownership
from .schema_storage import effective_uniques

_ROLES = {"get": "detail", "create": "create", "update": "update", "delete": "delete"}


def _values(step: TransactionStep) -> list[TransactionValue]:
    direct = [
        step.input,
        *(item.value for item in step.select),
        *(item.value for item in step.set if isinstance(item.value, TransactionValue)),
    ]
    return [found for value in direct for found in _values_of(value)]


def _all_steps(steps: list[TransactionStep]) -> list[TransactionStep]:
    result: list[TransactionStep] = []
    for step in steps:
        result += [step, *_all_steps(step.steps), *_all_steps(step.otherwise)]
    return result


def validate_data_steps(ir: DryvIR, operation: Operation, path: str) -> list[RuntimeIRDiagnostic]:
    if operation.query is None:
        return []
    query = ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
    if not isinstance(query, TransactionQuery):
        return []
    diagnostics: list[RuntimeIRDiagnostic] = []
    declared = {item.ref for item in operation.failures}
    required = operation.access.required()
    guaranteed = guaranteed_policies(ir, operation)

    def report(step: TransactionStep, message: str) -> None:
        diagnostics.append(
            _error(
                "ir.operation.data_step_invalid",
                f"step {step.name}: {message}",
                _child(path, "query"),
            )
        )

    records: dict[str, str] = {}
    for step in data_steps(query.steps):
        if step.target is not None and step.kind != "delete":
            records[step.name] = step.target.ref.removeprefix("#/schemas/")

    every = _all_steps(query.steps)
    used = [value for step in every for value in _values(step)]
    for value in [*used, *_values_of(query.result)]:
        # A value read from a record is read by the caller's permission.
        if value.kind != "step" or value.step not in records:
            continue
        for name, field in effective_fields(ir, records[value.step]):
            if (
                (not value.path or value.path[0] == name)
                and field.policy is not None
                and field.policy.read is not None
                and field.policy.read.ref not in required
            ):
                diagnostics.append(
                    _error(
                        "ir.operation.data_step_invalid",
                        f"step {value.step}: reading {name} requires the field's policy",
                        _child(path, "query"),
                    )
                )
    for step in every:
        for value in _values(step):
            if value.kind == "policy" and value.policy and value.policy.ref not in guaranteed:
                report(step, "a policy value must come from a policy the caller certainly passed")
        if step.event is not None and step.event not in operation.emits:
            report(step, "the operation must declare the event it emits")
        if step.kind not in DATA_STEPS or step.target is None:
            continue
        name = step.target.ref.removeprefix("#/schemas/")
        if step.target.ref.removeprefix("#/schemas/") not in ir.schemas:
            continue
        fields = dict(effective_fields(ir, name))
        for names, write in (
            ([item.field for item in step.select], False),
            ([item.field for item in step.set], True),
        ):
            for field_name in names:
                bound = fields.get(field_name)
                if bound is None or bound.policy is None:
                    continue
                policy = bound.policy.write if write else bound.policy.read
                if policy is not None and policy.ref not in required:
                    report(step, f"{field_name} requires the field's policy")
        if step.failure is not None and step.failure not in operation.failures:
            report(step, "the operation must declare the step's failure")
        if step.kind in {"create", "update"}:
            for _, rule in effective_uniques(ir, name):
                if rule.failure.ref not in declared:
                    report(step, f"the operation must declare {rule.failure.ref}")
        for binding in [] if step.scope is None else step.scope.bindings:
            if binding.root_ref() != step.target.ref:
                report(step, "the scope must constrain the step's record")
            if binding.through and soft_delete_marker(
                ir, binding.target.ref.removeprefix("#/schemas/")
            ):
                report(step, "ownership through a record that can be deleted is not yet supported")
        try:
            mutation = step_mutation(ir, step)
        except ValueError as error:
            report(step, str(error))
            continue
        ordinary = operation.model_copy(
            update={
                "role": _ROLES[step.kind],
                "query": None,
                "mutation": mutation,
                "scope": step.scope,
            }
        )
        for found in [
            *validate_operation_scope(ir, ordinary, _child(path, "query")),
            *validate_ownership(ir, ordinary, _child(path, "query")),
        ]:
            # `across` is checked on the operation itself.
            if ".across_" not in found.code:
                diagnostics.append(found)
    return diagnostics


def _values_of(value: TransactionValue) -> list[TransactionValue]:
    return [value, *(item for child in value.fields.values() for item in _values_of(child))]
