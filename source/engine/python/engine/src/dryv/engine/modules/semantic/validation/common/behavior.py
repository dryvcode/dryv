from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, OperationPortRef, ValueRef, WorkflowPortRef
from dryv.engine.modules.semantic.operations import operation_input_field
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .refs import _error, _registry_name


def _resolve_value_ref(ir: DryvIR, reference: ValueRef) -> object | None:
    for prefix, registry in (
        ("properties/primitives", ir.properties.primitives),
        ("properties/enums", ir.properties.enums),
        ("properties/composites", ir.properties.composites),
        ("properties/literals", ir.properties.literals),
        ("properties/unions", ir.properties.unions),
        ("properties/records", ir.properties.records),
        ("properties/tuples", ir.properties.tuples),
        ("properties/generics", ir.properties.generics),
        ("properties/temporal", ir.properties.temporal),
        ("schemas", ir.schemas),
    ):
        name = _registry_name(reference.ref, prefix)
        if name is not None:
            return registry.get(name)
    return None


def _validate_value_ref(
    ir: DryvIR,
    reference: ValueRef,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    if _resolve_value_ref(ir, reference) is not None:
        return []
    return [
        _error(
            "ir.value.unresolved_reference",
            f"value reference {reference.ref!r} does not resolve",
            path,
        )
    ]


def _value_ref_equal(left: ValueRef, right: ValueRef) -> bool:
    return left.ref == right.ref


def _resolve_operation_port(ir: DryvIR, reference: OperationPortRef) -> ValueRef | None:
    name = _registry_name(reference.ref, "operations")
    if name is None:
        return None
    operation = ir.operations.get(name)
    if operation is None:
        return None
    if reference.direction == "output":
        return operation.output.value if operation.output is not None else None
    if reference.field is None:
        # The whole input: valid when the input is one schema.
        return operation.input.schema_ if operation.input is not None else None
    field = operation_input_field(ir, operation, reference.field)
    return field.value if field is not None else None


def _resolve_workflow_port(ir: DryvIR, reference: WorkflowPortRef) -> ValueRef | None:
    name = _registry_name(reference.ref, "workflows")
    if name is None:
        return None
    workflow = ir.workflows.get(name)
    if workflow is None:
        return None
    ports = workflow.inputs if reference.direction == "input" else workflow.outputs
    if reference.index >= len(ports):
        return None
    return ports[reference.index].value
