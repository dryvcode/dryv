from __future__ import annotations

from collections.abc import Sequence

from pydantic import TypeAdapter

from dryv.engine.contracts.semantic import (
    DryvIR,
    EventPayloadSource,
    OperationStep,
    StepOutputSource,
    ValueRef,
    WaitStep,
    WorkflowInputSource,
    WorkflowStep,
)
from dryv.engine.contracts.semantic.behavior.workflows import JoinStep
from dryv.engine.modules.semantic.operations import workflow_step_inputs
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _registry_name,
    _validate_group_reference,
    _validate_value_ref,
    _value_ref_equal,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _step_ref_valid(ir: DryvIR, workflow_name: str, reference: object) -> bool:
    ref = getattr(reference, "ref", None)
    step = getattr(reference, "step", None)
    if not isinstance(ref, str) or not isinstance(step, str):
        return False
    target_name = _registry_name(ref, "workflows")
    return target_name == workflow_name and step in ir.workflows[workflow_name].steps


def _source_value_root(
    ir: DryvIR,
    workflow_name: str,
    source: object,
    path: str,
) -> tuple[ValueRef | None, list[RuntimeIRDiagnostic]]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    workflow = ir.workflows[workflow_name]

    if isinstance(source, WorkflowInputSource):
        port = source.port
        target_name = _registry_name(port.ref, "workflows")
        if (
            target_name != workflow_name
            or port.direction != "input"
            or port.index >= len(workflow.inputs)
        ):
            diagnostics.append(
                _error(
                    "ir.workflow.source_port_invalid",
                    "workflow-input source must reference an input port of the owning workflow",
                    path,
                )
            )
            return None, diagnostics
        return workflow.inputs[port.index].value, diagnostics

    if isinstance(source, StepOutputSource):
        if not _step_ref_valid(ir, workflow_name, source.step):
            diagnostics.append(
                _error(
                    "ir.workflow.source_step_unresolved",
                    "step-output source must reference a step of the owning workflow",
                    path,
                )
            )
            return None, diagnostics
        step = workflow.steps[source.step.step]
        if isinstance(step, OperationStep):
            target_name = _registry_name(step.operation.ref, "operations")
            operation = None if target_name is None else ir.operations.get(target_name)
            if operation is None or operation.output is None or source.index != 0:
                diagnostics.append(
                    _error(
                        "ir.workflow.source_output_invalid",
                        "step-output source does not resolve to an Operation output port",
                        path,
                    )
                )
                return None, diagnostics
            return operation.output.value, diagnostics
        if isinstance(step, WorkflowStep):
            target_name = _registry_name(step.workflow.ref, "workflows")
            nested = None if target_name is None else ir.workflows.get(target_name)
            if nested is None or source.index >= len(nested.outputs):
                diagnostics.append(
                    _error(
                        "ir.workflow.source_output_invalid",
                        "step-output source does not resolve to a nested Workflow output port",
                        path,
                    )
                )
                return None, diagnostics
            return nested.outputs[source.index].value, diagnostics
        if isinstance(step, JoinStep) and source.index < len(step.outputs):
            return step.outputs[source.index].value, diagnostics
        diagnostics.append(
            _error(
                "ir.workflow.source_output_invalid",
                "wait steps expose Event payloads, not generic step outputs",
                path,
            )
        )
        return None, diagnostics

    if isinstance(source, EventPayloadSource):
        if not _step_ref_valid(ir, workflow_name, source.step):
            diagnostics.append(
                _error(
                    "ir.workflow.event_payload_step_unresolved",
                    "event-payload source must reference a wait step of the owning workflow",
                    path,
                )
            )
            return None, diagnostics
        step = workflow.steps[source.step.step]
        if not isinstance(step, WaitStep):
            diagnostics.append(
                _error(
                    "ir.workflow.event_payload_source_invalid",
                    "event-payload source must reference a wait step",
                    path,
                )
            )
            return None, diagnostics
        event_name = _registry_name(step.event.ref, "events")
        event = None if event_name is None else ir.events.get(event_name)
        if event is None or event.payload is None:
            diagnostics.append(
                _error(
                    "ir.workflow.event_payload_unavailable",
                    "wait step Event does not expose a payload",
                    path,
                )
            )
            return None, diagnostics
        return event.payload, diagnostics

    diagnostics.append(
        _error(
            "ir.workflow.source_invalid",
            "workflow value source is not supported",
            path,
        )
    )
    return None, diagnostics


def _source_value(
    ir: DryvIR, workflow_name: str, source: object, path: str
) -> tuple[ValueRef | None, list[RuntimeIRDiagnostic]]:
    value, diagnostics = _source_value_root(ir, workflow_name, source, path)
    if (
        value is not None
        and isinstance(source, (WorkflowInputSource, StepOutputSource, EventPayloadSource))
        and source.path
    ):
        from dryv.engine.modules.semantic.execution import resolve_path

        try:
            resolved = resolve_path(ir, value.ref, source.path)
            if (
                resolved.ref is None
                or resolved.array is not None
                or resolved.optional
                or resolved.nullable
            ):
                raise ValueError("workflow ports require a present non-null named value")
            value = TypeAdapter(ValueRef).validate_python({"$ref": resolved.ref})
        except ValueError as error:
            diagnostics.append(_error("ir.workflow.source_path_invalid", str(error), path))
            value = None
    return value, diagnostics


def _validate_step_bindings(
    ir: DryvIR,
    workflow_name: str,
    step_name: str,
    target_inputs: Sequence[object],
    bindings: Sequence[object],
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    seen_targets: set[int] = set()
    base = _child("#/workflows", workflow_name, "steps", step_name, "inputs")
    for index, binding in enumerate(bindings):
        binding_path = _child(base, str(index))
        target = getattr(binding, "target", -1)
        source = getattr(binding, "source", None)
        if not isinstance(target, int) or target < 0 or target >= len(target_inputs):
            diagnostics.append(
                _error(
                    "ir.workflow.target_input_invalid",
                    "workflow step binding targets an input port that does not exist",
                    _child(binding_path, "target"),
                )
            )
            continue
        if target in seen_targets:
            diagnostics.append(
                _error(
                    "ir.workflow.target_input_duplicate",
                    f"workflow step input port {target} is bound more than once",
                    _child(binding_path, "target"),
                )
            )
            continue
        seen_targets.add(target)
        source_value, source_diagnostics = _source_value(
            ir, workflow_name, source, _child(binding_path, "source")
        )
        diagnostics.extend(source_diagnostics)
        target_value = getattr(target_inputs[target], "value", None)
        if (
            source_value is not None
            and target_value is not None
            and not _value_ref_equal(source_value, target_value)
        ):
            diagnostics.append(
                _error(
                    "ir.workflow.input_type_mismatch",
                    "workflow value source does not match the target input port",
                    binding_path,
                )
            )

    for missing in sorted(set(range(len(target_inputs))) - seen_targets):
        diagnostics.append(
            _error(
                "ir.workflow.target_input_unbound",
                f"workflow step input port {missing} is not bound",
                base,
            )
        )
    return diagnostics


def _validate_workflows(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, workflow in ir.workflows.items():
        path = _child("#/workflows", name)
        diagnostics.extend(_validate_group_reference(ir, workflow.group, _child(path, "group")))
        for slot_name, ports in (("inputs", workflow.inputs), ("outputs", workflow.outputs)):
            for index, port in enumerate(ports):
                diagnostics.extend(
                    _validate_value_ref(
                        ir, port.value, _child(path, slot_name, str(index), "value")
                    )
                )

        if not _step_ref_valid(ir, name, workflow.start):
            diagnostics.append(
                _error(
                    "ir.workflow.start_unresolved",
                    "workflow start must reference a step of the same workflow",
                    _child(path, "start"),
                )
            )

        for step_name, step in workflow.steps.items():
            step_path = _child(path, "steps", step_name)
            if isinstance(step, OperationStep):
                operation_name = _registry_name(step.operation.ref, "operations")
                operation = None if operation_name is None else ir.operations.get(operation_name)
                if operation is None:
                    diagnostics.append(
                        _error(
                            "ir.workflow.operation_unresolved",
                            f"workflow operation {step.operation.ref!r} does not resolve",
                            _child(step_path, "operation"),
                        )
                    )
                else:
                    diagnostics.extend(
                        _validate_step_bindings(
                            ir,
                            name,
                            step_name,
                            # Workflow steps still bind by position: the input fields in order.
                            workflow_step_inputs(operation),
                            step.inputs,
                        )
                    )
            elif isinstance(step, WorkflowStep):
                nested_name = _registry_name(step.workflow.ref, "workflows")
                nested = None if nested_name is None else ir.workflows.get(nested_name)
                if nested is None:
                    diagnostics.append(
                        _error(
                            "ir.workflow.unresolved_reference",
                            f"nested workflow {step.workflow.ref!r} does not resolve",
                            _child(step_path, "workflow"),
                        )
                    )
                elif nested_name == name:
                    diagnostics.append(
                        _error(
                            "ir.workflow.recursive_step",
                            "a workflow cannot directly invoke itself",
                            _child(step_path, "workflow"),
                        )
                    )
                else:
                    diagnostics.extend(
                        _validate_step_bindings(ir, name, step_name, nested.inputs, step.inputs)
                    )
            elif isinstance(step, WaitStep):
                event_name = _registry_name(step.event.ref, "events")
                if event_name is None or event_name not in ir.events:
                    diagnostics.append(
                        _error(
                            "ir.event.unresolved_reference",
                            f"wait Event {step.event.ref!r} does not resolve",
                            _child(step_path, "event"),
                        )
                    )

        seen_output_targets: set[int] = set()
        for index, binding in enumerate(workflow.output_bindings):
            binding_path = _child(path, "output_bindings", str(index))
            target = binding.target
            target_name = _registry_name(target.ref, "workflows")
            if (
                target_name != name
                or target.direction != "output"
                or target.index >= len(workflow.outputs)
            ):
                diagnostics.append(
                    _error(
                        "ir.workflow.output_target_invalid",
                        "workflow output binding must target an output port of the same workflow",
                        _child(binding_path, "target"),
                    )
                )
                continue
            if target.index in seen_output_targets:
                diagnostics.append(
                    _error(
                        "ir.workflow.output_target_duplicate",
                        f"workflow output port {target.index} is bound more than once",
                        _child(binding_path, "target"),
                    )
                )
                continue
            seen_output_targets.add(target.index)
            source_value, source_diagnostics = _source_value(
                ir, name, binding.source, _child(binding_path, "source")
            )
            diagnostics.extend(source_diagnostics)
            if source_value is not None and not _value_ref_equal(
                source_value, workflow.outputs[target.index].value
            ):
                diagnostics.append(
                    _error(
                        "ir.workflow.output_type_mismatch",
                        "workflow value source does not match the target output port",
                        binding_path,
                    )
                )

        for missing in sorted(set(range(len(workflow.outputs))) - seen_output_targets):
            diagnostics.append(
                _error(
                    "ir.workflow.output_unbound",
                    f"workflow output port {missing} is not bound",
                    _child(path, "output_bindings"),
                )
            )

        for index, transition in enumerate(workflow.transitions):
            transition_path = _child(path, "transitions", str(index))
            for key, reference in (("from", transition.from_ref), ("to", transition.to)):
                if not _step_ref_valid(ir, name, reference):
                    diagnostics.append(
                        _error(
                            "ir.workflow.transition_unresolved",
                            f"workflow transition {key} does not resolve within the same workflow",
                            _child(transition_path, key),
                        )
                    )
            if transition.when is not None:
                policy_name = _registry_name(transition.when.ref, "policies")
                if policy_name is None or policy_name not in ir.policies:
                    diagnostics.append(
                        _error(
                            "ir.policy.unresolved_reference",
                            f"workflow transition policy {transition.when.ref!r} does not resolve",
                            _child(transition_path, "when"),
                        )
                    )
    return diagnostics
