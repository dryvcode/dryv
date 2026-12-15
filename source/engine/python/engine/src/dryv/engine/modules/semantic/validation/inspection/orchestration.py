from __future__ import annotations

from dryv.engine.contracts.semantic import (
    Dependency,
    DryvIR,
    EventPayloadSource,
    OperationStep,
    StepOutputSource,
    WorkflowInputSource,
    WorkflowStep,
)
from dryv.engine.modules.semantic.ownership import iter_owned_declarations

from .dependencies import _append_refs


def _source_target(source: object) -> str:
    if isinstance(source, WorkflowInputSource):
        return f"{source.port.ref}::{source.port.direction}[{source.port.index}]"
    if isinstance(source, StepOutputSource):
        return f"{source.step.ref}::step[{source.step.step}].output[{source.index}]"
    if isinstance(source, EventPayloadSource):
        return f"{source.step.ref}::step[{source.step.step}].event-payload"
    return "#/<unknown-workflow-source>"


def _inspect_orchestration(ir: DryvIR, dependencies: list[Dependency]) -> None:
    for workflow_name, workflow in ir.workflows.items():
        workflow_ref = f"#/workflows/{workflow_name}"
        for index, port in enumerate(workflow.inputs):
            dependencies.append(
                Dependency(
                    source=f"{workflow_ref}/inputs/{index}",
                    target=port.value.ref,
                    reason="type",
                )
            )
        for index, port in enumerate(workflow.outputs):
            dependencies.append(
                Dependency(
                    source=f"{workflow_ref}/outputs/{index}",
                    target=port.value.ref,
                    reason="type",
                )
            )
        for step_name, step in workflow.steps.items():
            step_ref = f"{workflow_ref}::step[{step_name}]"
            if isinstance(step, OperationStep):
                dependencies.append(
                    Dependency(source=step_ref, target=step.operation.ref, reason="operation")
                )
                for input_binding in step.inputs:
                    dependencies.append(
                        Dependency(
                            source=step_ref,
                            target=_source_target(input_binding.source),
                            reason="binding",
                        )
                    )
            elif isinstance(step, WorkflowStep):
                dependencies.append(
                    Dependency(source=step_ref, target=step.workflow.ref, reason="workflow")
                )
                for input_binding in step.inputs:
                    dependencies.append(
                        Dependency(
                            source=step_ref,
                            target=_source_target(input_binding.source),
                            reason="binding",
                        )
                    )
            elif step.kind == "wait":
                dependencies.append(
                    Dependency(source=step_ref, target=step.event.ref, reason="event")
                )
        for output_binding in workflow.output_bindings:
            dependencies.append(
                Dependency(
                    source=f"{workflow_ref}/output_bindings",
                    target=_source_target(output_binding.source),
                    reason="binding",
                )
            )
        for transition in workflow.transitions:
            dependencies.append(
                Dependency(
                    source=workflow_ref,
                    target=f"{transition.from_ref.ref}::step[{transition.from_ref.step}]",
                    reason="transition",
                )
            )
            dependencies.append(
                Dependency(
                    source=workflow_ref,
                    target=f"{transition.to.ref}::step[{transition.to.step}]",
                    reason="transition",
                )
            )
            if transition.when is not None:
                dependencies.append(
                    Dependency(
                        source=workflow_ref,
                        target=transition.when.ref,
                        reason="policy",
                    )
                )

    for feature_name, feature in ir.features.items():
        dependencies.append(
            Dependency(
                source=f"#/features/{feature_name}",
                target=feature.group.ref,
                reason="composition",
            )
        )

    for declaration in iter_owned_declarations(ir):
        dependencies.append(
            Dependency(source=declaration.ref, target=declaration.group.ref, reason="composition")
        )
        if declaration.feature is not None:
            dependencies.append(
                Dependency(
                    source=declaration.ref,
                    target=declaration.feature.ref,
                    reason="composition",
                )
            )

    for application_name, application in ir.applications.items():
        application_ref = f"#/applications/{application_name}"
        _append_refs(dependencies, application_ref, application.groups, "composition")
        _append_refs(dependencies, application_ref, application.policies, "policy")
        _append_refs(dependencies, application_ref, application.surfaces, "composition")
        for index, relay in enumerate(application.relays or ()):
            origin = f"{application_ref}/relays/{index}"
            dependencies.append(
                Dependency(source=origin, target=relay.application.ref, reason="composition")
            )
            dependencies.append(
                Dependency(source=origin, target=relay.operation.ref, reason="operation")
            )
            _append_refs(dependencies, origin, relay.policies, "policy")
        if application.theme is not None:
            dependencies.append(
                Dependency(
                    source=application_ref,
                    target=application.theme.ref,
                    reason="composition",
                )
            )
        for destination_name, destination in application.destinations.items():
            dependencies.append(
                Dependency(
                    source=f"{application_ref}/destinations/{destination_name}",
                    target=destination.view.ref,
                    reason="composition",
                )
            )
        for transition_name, application_transition in application.transitions.items():
            if application_transition.operation is not None:
                dependencies.append(
                    Dependency(
                        source=f"{application_ref}/transitions/{transition_name}",
                        target=application_transition.operation.ref,
                        reason="operation",
                    )
                )

    for theme_name, theme in ir.themes.items():
        dependencies.append(
            Dependency(
                source=f"#/themes/{theme_name}",
                target=theme.group.ref,
                reason="composition",
            )
        )
