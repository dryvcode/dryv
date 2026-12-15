from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.workflows import (
    EventPayloadSource,
    OperationStep,
    Step,
    StepCompensation,
    StepInputBinding,
    StepOutputSource,
    WaitCorrelation,
    WaitStep,
    Workflow,
    WorkflowInputSource,
    WorkflowOutputBinding,
    WorkflowStep,
)
from dryv.engine.contracts.semantic.foundation.refs import WorkflowPortRef, WorkflowStepRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .behavior_base import _object, _optional
from .behavior_operation_facets import BehaviorOperationFacetProjector
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .session_error import ContextProjectionError


class BehaviorWorkflowProjector(BehaviorOperationFacetProjector):
    def project_workflow(
        self,
        identity: SubjectIdentity,
        source: Workflow,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("workflow"))
        fields, handled = self._metadata(identity, source, request, "workflow")
        for child in children:
            if child.name in handled:
                continue
            if child.name in {"on_failure", "on_cancel", "on_race_loss"}:
                fields.append(
                    ProjectedField(child.name, ProjectedScalar(getattr(source, child.name)))
                )
            elif child.name == "inputs":
                fields.append(
                    ProjectedField(
                        "inputs",
                        self._project_ports(identity.ref, "input", source.inputs, child),
                    )
                )
            elif child.name == "outputs":
                fields.append(
                    ProjectedField(
                        "outputs",
                        self._project_ports(identity.ref, "output", source.outputs, child),
                    )
                )
            elif child.name == "start":
                fields.append(
                    ProjectedField("start", self._workflow_step_link(source.start, child))
                )
            elif child.name == "steps":
                steps = tuple(
                    self._workflow_step(name, step, child)
                    for name, step in sorted(source.steps.items())
                )
                fields.append(ProjectedField("steps", ProjectedCollection(steps)))
            elif child.name == "transitions":
                items = []
                for transition in source.transitions:
                    transition_fields: list[ProjectedField] = []
                    for requested in requested_children(
                        child, ContextTypeRef("workflow-transition")
                    ):
                        if requested.name == "from":
                            transition_fields.append(
                                ProjectedField(
                                    "from",
                                    self._workflow_step_link(transition.from_ref, requested),
                                )
                            )
                        elif requested.name == "to":
                            transition_fields.append(
                                ProjectedField(
                                    "to",
                                    self._workflow_step_link(transition.to, requested),
                                )
                            )
                        elif requested.name == "policy":
                            transition_fields.append(
                                ProjectedField(
                                    "policy",
                                    ProjectedNull()
                                    if transition.when is None
                                    else project_semantic_link(
                                        semantic_link_source(transition.when.ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                    items.append(_object(transition_fields))
                fields.append(ProjectedField("transitions", ProjectedCollection(tuple(items))))
            elif child.name == "output_bindings":
                fields.append(
                    ProjectedField(
                        "output_bindings",
                        ProjectedCollection(
                            tuple(
                                self._workflow_output_binding(item, child)
                                for item in source.output_bindings
                            )
                        ),
                    )
                )
            else:
                self._unsupported("WorkflowContext", child.name)
        return _object(fields)

    def _workflow_step(self, name: str, step: Step, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        wait = step if isinstance(step, WaitStep) else None
        call = step if isinstance(step, (OperationStep, WorkflowStep)) else None
        for child in requested_children(request, ContextTypeRef("workflow-step")):
            key = child.name
            if key == "name":
                fields.append(ProjectedField(key, self.names.project(name, child)))
            elif key == "kind":
                fields.append(ProjectedField(key, ProjectedScalar(step.kind)))
            elif key in {"operation", "access", "execution"}:
                if isinstance(step, OperationStep):
                    fields.append(self._invocation_field(step, child))
                else:
                    fields.append(ProjectedField(key, ProjectedNull()))
            elif key in {"event", "workflow"}:
                target = None
                if key == "event" and wait is not None:
                    target = wait.event.ref
                if key == "workflow" and isinstance(step, WorkflowStep):
                    target = step.workflow.ref
                fields.append(
                    ProjectedField(
                        key,
                        ProjectedNull()
                        if target is None
                        else project_semantic_link(semantic_link_source(target), child, self.names),
                    )
                )
            elif key == "timeout":
                seconds = wait.timeout.seconds if wait and wait.timeout else None
                fields.append(ProjectedField(key, self._seconds(seconds, child)))
            elif key == "inputs":
                fields.append(self._workflow_bindings(call.inputs if call else [], child))
            elif key == "compensation":
                undo = call.compensation if call else None
                fields.append(
                    ProjectedField(
                        key,
                        ProjectedNull()
                        if undo is None
                        else _object(
                            [
                                self._invocation_field(undo, field)
                                for field in requested_children(
                                    child, ContextTypeRef("workflow-compensation")
                                )
                            ]
                        ),
                    )
                )
            elif key == "correlation":
                keys = wait.correlation if wait else []
                fields.append(
                    ProjectedField(
                        key,
                        ProjectedCollection(
                            tuple(self._workflow_correlation(item, child) for item in keys)
                        ),
                    )
                )
            elif key == "payload":
                event = (
                    self.session.ir.events[wait.event.ref.removeprefix("#/events/")]
                    if wait
                    else None
                )
                fields.append(
                    ProjectedField(
                        key,
                        ProjectedNull()
                        if event is None or event.payload is None
                        else self.semantic.project_value_ref(event.payload, child),
                    )
                )
            else:
                self._unsupported("WorkflowStepContext", key)
        return _object(fields)

    def _workflow_bindings(
        self, bindings: list[StepInputBinding], child: RequestedField
    ) -> ProjectedField:
        return ProjectedField(
            "inputs",
            ProjectedCollection(tuple(self._step_input_binding(item, child) for item in bindings)),
        )

    def _invocation_field(
        self, call: OperationStep | StepCompensation, child: RequestedField
    ) -> ProjectedField:
        ref = call.operation.ref
        if child.name == "operation":
            return ProjectedField(
                "operation", project_semantic_link(semantic_link_source(ref), child, self.names)
            )
        if child.name == "inputs":
            return self._workflow_bindings(call.inputs, child)
        operation = self._operation(ref)
        if child.name == "access":
            return ProjectedField("access", self._project_access(operation, child))
        return ProjectedField("execution", self._project_execution(operation, child))

    def _workflow_correlation(
        self, key: WaitCorrelation, request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("workflow-correlation")):
            if child.name == "source":
                fields.append(
                    ProjectedField("source", self._workflow_value_source(key.source, child))
                )
            elif child.name == "event_path":
                fields.append(self._workflow_path(key.event_path, child))
        return _object(fields)

    def _workflow_path(self, path: list[str], child: RequestedField) -> ProjectedField:
        return ProjectedField(
            child.name,
            ProjectedCollection(tuple(self.names.project(segment, child) for segment in path)),
        )

    def _step_input_binding(
        self,
        source: StepInputBinding,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("step-input-binding")):
            if child.name == "target":
                fields.append(ProjectedField("target", ProjectedScalar(source.target)))
            elif child.name == "source":
                fields.append(
                    ProjectedField("source", self._workflow_value_source(source.source, child))
                )
        return _object(fields)

    def _workflow_output_binding(
        self,
        source: WorkflowOutputBinding,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("workflow-output-binding")):
            if child.name == "target":
                fields.append(
                    ProjectedField("target", self._workflow_port_link(source.target, child))
                )
            elif child.name == "source":
                fields.append(
                    ProjectedField("source", self._workflow_value_source(source.source, child))
                )
        return _object(fields)

    def _workflow_value_source(
        self,
        source: WorkflowInputSource | StepOutputSource | EventPayloadSource,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("workflow-value-source")):
            if child.name == "path":
                fields.append(self._workflow_path(source.path, child))
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "port":
                fields.append(
                    ProjectedField(
                        "port",
                        self._workflow_port_link(source.port, child)
                        if isinstance(source, WorkflowInputSource)
                        else ProjectedNull(),
                    )
                )
            elif child.name == "step":
                step = (
                    source.step
                    if isinstance(source, (StepOutputSource, EventPayloadSource))
                    else None
                )
                fields.append(
                    ProjectedField(
                        "step",
                        ProjectedNull() if step is None else self._workflow_step_link(step, child),
                    )
                )
            elif child.name == "index":
                index = source.index if isinstance(source, StepOutputSource) else None
                fields.append(ProjectedField("index", _optional(index)))
        return _object(fields)

    def _workflow_port_link(
        self,
        source: WorkflowPortRef,
        request: RequestedField,
    ) -> ProjectedObject:
        workflow = self._workflow(source.ref)
        ports = workflow.inputs if source.direction == "input" else workflow.outputs
        if source.index >= len(ports):
            raise ContextProjectionError(
                "context.projection.port_missing",
                f"workflow port {source.ref!r} {source.direction}[{source.index}] is unavailable",
            )
        port = ports[source.index]
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("workflow-port-link")):
            if child.name == "workflow":
                fields.append(
                    ProjectedField(
                        "workflow",
                        project_semantic_link(semantic_link_source(source.ref), child, self.names),
                    )
                )
            elif child.name == "direction":
                fields.append(ProjectedField("direction", ProjectedScalar(source.direction)))
            elif child.name == "index":
                fields.append(ProjectedField("index", ProjectedScalar(source.index)))
            elif child.name == "name":
                fields.append(
                    ProjectedField(
                        "name",
                        self.names.project(
                            port.name or f"{source.direction}_{source.index}", child
                        ),
                    )
                )
            elif child.name == "value":
                fields.append(
                    ProjectedField("value", self.semantic.project_value_ref(port.value, child))
                )
        return _object(fields)

    def _workflow_step_link(
        self,
        source: WorkflowStepRef,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("workflow-step-link")):
            if child.name == "workflow":
                fields.append(
                    ProjectedField(
                        "workflow",
                        project_semantic_link(semantic_link_source(source.ref), child, self.names),
                    )
                )
            elif child.name == "name":
                fields.append(ProjectedField("name", self.names.project(source.step, child)))
        return _object(fields)

    def _workflow(self, ref: str) -> Workflow:
        key = ref.removeprefix("#/workflows/")
        source = self.session.ir.workflows.get(key)
        if source is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"workflow reference {ref!r} does not resolve",
            )
        return source
