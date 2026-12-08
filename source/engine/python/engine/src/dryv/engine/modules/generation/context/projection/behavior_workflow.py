from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.workflows import (
    EventPayloadSource,
    OperationStep,
    StepInputBinding,
    StepOutputSource,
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
            if child.name == "inputs":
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
                items = []
                for name, step in sorted(source.steps.items()):
                    step_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("workflow-step")):
                        if requested.name == "name":
                            step_fields.append(
                                ProjectedField("name", self.names.project(name, requested))
                            )
                        elif requested.name == "kind":
                            step_fields.append(ProjectedField("kind", ProjectedScalar(step.kind)))
                        elif requested.name == "operation":
                            ref = step.operation.ref if isinstance(step, OperationStep) else None
                            step_fields.append(
                                ProjectedField(
                                    "operation",
                                    ProjectedNull()
                                    if ref is None
                                    else project_semantic_link(
                                        semantic_link_source(ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                        elif requested.name == "workflow":
                            ref = step.workflow.ref if isinstance(step, WorkflowStep) else None
                            step_fields.append(
                                ProjectedField(
                                    "workflow",
                                    ProjectedNull()
                                    if ref is None
                                    else project_semantic_link(
                                        semantic_link_source(ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                        elif requested.name == "event":
                            ref = step.event.ref if isinstance(step, WaitStep) else None
                            step_fields.append(
                                ProjectedField(
                                    "event",
                                    ProjectedNull()
                                    if ref is None
                                    else project_semantic_link(
                                        semantic_link_source(ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                        elif requested.name == "timeout":
                            seconds = (
                                step.timeout.seconds
                                if isinstance(step, WaitStep) and step.timeout is not None
                                else None
                            )
                            step_fields.append(
                                ProjectedField("timeout", self._seconds(seconds, requested))
                            )
                        elif requested.name == "inputs":
                            bindings = (
                                step.inputs
                                if isinstance(step, (OperationStep, WorkflowStep))
                                else []
                            )
                            step_fields.append(
                                ProjectedField(
                                    "inputs",
                                    ProjectedCollection(
                                        tuple(
                                            self._step_input_binding(item, requested)
                                            for item in bindings
                                        )
                                    ),
                                )
                            )
                    items.append(_object(step_fields))
                fields.append(ProjectedField("steps", ProjectedCollection(tuple(items))))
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
            if child.name == "kind":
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
