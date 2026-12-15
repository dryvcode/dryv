from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.behavior.workflows import JoinStep, WaitStep
from dryv.engine.modules.semantic.execution import (
    execution_workflows,
    resolve_path,
    shape,
    validate_calls,
    validate_payload,
    validate_structure,
)
from dryv.engine.modules.semantic.operations import workflow_step_inputs
from dryv.engine.modules.semantic.validation.common import _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .workflows import _source_value, _validate_step_bindings


def validate_execution(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    try:
        validate_calls(ir)
    except (ValueError, KeyError) as error:
        diagnostics.append(_error("ir.execution.workflow_recursion", str(error), "#/workflows"))
    for name, operation in ir.operations.items():
        try:
            events = {item.ref for item in operation.emits}
            bindings = {item.event.ref for item in operation.emissions}
            if not bindings <= events or len(bindings) != len(operation.emissions):
                raise ValueError("emission mappings must uniquely bind declared emitted events")
            for emission in operation.emissions:
                event = ir.events.get(emission.event.ref.removeprefix("#/events/"))
                if event is None or event.payload is None:
                    raise ValueError("payload binding requires a declared payload Event")
                validate_payload(ir, operation, emission.payload, shape(ir, event.payload.ref))
        except (ValueError, KeyError) as error:
            diagnostics.append(
                _error(
                    "ir.execution.emission_invalid", str(error), f"#/operations/{name}/emissions"
                )
            )
    durable: set[str] = set()
    for app in ir.applications.values():
        if app.execution is None:
            continue
        try:
            durable.update(execution_workflows(ir, (item.ref for item in app.execution.workflows)))
        except ValueError:
            # Direct and nested missing references have their own path-specific diagnostics.
            continue
    for name, workflow in ir.workflows.items():
        try:
            ref = f"#/workflows/{name}"
            validate_structure(ref, workflow, durable=ref in durable)
            for step_name, step in workflow.steps.items():
                compensation = getattr(step, "compensation", None)
                if compensation is not None:
                    compensation_operation = ir.operations.get(
                        compensation.operation.ref.removeprefix("#/operations/")
                    )
                    if compensation_operation is None:
                        raise ValueError("compensation operation does not resolve")
                    errors = _validate_step_bindings(
                        ir,
                        name,
                        step_name,
                        workflow_step_inputs(compensation_operation),
                        compensation.inputs,
                    )
                    if errors:
                        raise ValueError("; ".join(error.message for error in errors))
                if isinstance(step, JoinStep):
                    for binding in step.bindings:
                        actual, errors = _source_value(
                            ir, name, binding.source, f"#/workflows/{name}"
                        )
                        if (
                            errors
                            or actual is None
                            or binding.target >= len(step.outputs)
                            or actual.ref != step.outputs[binding.target].value.ref
                        ):
                            raise ValueError(
                                "join output binding must match its canonical output type"
                            )
                if isinstance(step, WaitStep):
                    event = ir.events.get(step.event.ref.removeprefix("#/events/"))
                    for key in step.correlation:
                        if event is None or event.payload is None:
                            raise ValueError("correlated wait requires an Event payload")
                        target = resolve_path(ir, event.payload.ref, key.event_path)
                        source, errors = _source_value(ir, name, key.source, f"#/workflows/{name}")
                        if (
                            errors
                            or source is None
                            or source.ref != target.ref
                            or target.nullable
                            or target.optional
                            or target.array is not None
                            or target.ref is None
                            or not target.ref.startswith(
                                (
                                    "#/properties/primitives/",
                                    "#/properties/enums/",
                                    "#/properties/temporal/",
                                )
                            )
                        ):
                            raise ValueError(
                                "wait correlation must bind matching present scalar types"
                            )
        except (ValueError, KeyError) as error:
            diagnostics.append(
                _error("ir.execution.workflow_invalid", str(error), f"#/workflows/{name}")
            )
    for name, application in ir.applications.items():
        if application.execution is None:
            continue
        execution = application.execution
        store = ir.stores.get(execution.store.ref.removeprefix("#/stores/"))
        if (
            store is None
            or store.execution is None
            or not any(
                access.store.ref == execution.store.ref and access.write
                for access in application.stores
            )
        ):
            diagnostics.append(
                _error(
                    "ir.execution.store_invalid",
                    "execution coordinator requires declared infrastructure and application write access",
                    f"#/applications/{name}/execution",
                )
            )
        for reference in execution.workflows:
            if reference.ref.removeprefix("#/workflows/") not in ir.workflows:
                diagnostics.append(
                    _error(
                        "ir.execution.workflow_unresolved",
                        "execution workflow does not resolve",
                        f"#/applications/{name}/execution/workflows",
                    )
                )
    return diagnostics
