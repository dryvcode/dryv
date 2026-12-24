from __future__ import annotations

from dryv.engine.contracts.semantic import (
    CollectPart,
    CompositeProperty,
    DryvIR,
    EnumProperty,
    Event,
    EventOperationListener,
    EventPayloadSource,
    EventWorkflowListener,
    Expression,
    ExpressionRef,
    Failure,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    InvokePart,
    LiteralProperty,
    Operation,
    OperationStep,
    Policy,
    PresentPart,
    PropertyDefinitionBase,
    RecordProperty,
    Schema,
    SchemaField,
    StepOutputSource,
    TemporalProperty,
    TupleProperty,
    UnionProperty,
    View,
    WaitStep,
    Workflow,
    WorkflowInputSource,
    WorkflowStep,
)
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryAggregateSelection,
    QueryColumn,
    QueryExpressionSelection,
    QueryFieldSelection,
    QueryPredicate,
    QueryRelatedSelection,
    QuerySelection,
    leaf_conditions,
)
from dryv.engine.contracts.semantic.definitions.schemas import SourceFieldInput
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.contracts.semantic.foundation.refs import (
    OperationPortRef,
    SchemaFieldRef,
    ViewContextRef,
    WorkflowPortRef,
    WorkflowStepRef,
)
from dryv.engine.contracts.semantic.interfaces.experience import Part
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.generation.planning.selection.index import (
    IndexedSemanticSubject,
)
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.transactions import transaction_operations
from dryv.engine.modules.semantic.validation.common.behavior import _resolve_operation_port

from .expression_references import (
    _expression_value_refs,
    _temporal_value_refs,
    _type_expression_refs,
)
from .reference_identity import _add_raw_ref, _add_reference


def _add_schema_field_ref(target: set[SubjectIdentity], reference: SchemaFieldRef | None) -> None:
    if reference is not None:
        _add_raw_ref(target, reference.ref)


def _add_operation_port_ref(
    target: set[SubjectIdentity],
    reference: OperationPortRef,
    *,
    owning_operation: str | None = None,
) -> None:
    if owning_operation is not None and reference.ref == owning_operation:
        return
    _add_raw_ref(target, reference.ref)


def _add_view_context_ref(
    target: set[SubjectIdentity],
    reference: ViewContextRef,
) -> None:
    _add_raw_ref(target, reference.ref)


def _add_workflow_owned_ref(
    target: set[SubjectIdentity],
    reference: WorkflowPortRef | WorkflowStepRef,
    *,
    owning_workflow: str,
) -> None:
    if reference.ref != owning_workflow:
        _add_raw_ref(target, reference.ref)


def _field_refs(field: SchemaField, target: set[SubjectIdentity]) -> None:
    _add_raw_ref(target, field.ref)
    if isinstance(field.default, ExpressionRef):
        _add_reference(target, field.default)
    if field.policy is not None:
        if field.policy.read is not None:
            _add_reference(target, field.policy.read)
        if field.policy.write is not None:
            _add_reference(target, field.policy.write)
    if field.relation is not None:
        _add_schema_field_ref(target, field.relation.target)
    if field.related is not None:
        _add_schema_field_ref(target, field.related.via)
        _add_schema_field_ref(target, field.related.inverse)
    for source in (field.sources or {}).values():
        _add_operation_port_ref(target, source.output)
        for binding in source.inputs or []:
            _add_operation_port_ref(target, binding.target)
            if isinstance(binding.source, SourceFieldInput):
                _add_schema_field_ref(target, binding.source.value)


def _schema_refs(
    schema: Schema,
    target: set[SubjectIdentity],
    *,
    ir: DryvIR | None,
    schema_ref: str,
) -> None:
    for owner in schema.owner or []:
        if owner.policy is not None:
            _add_reference(target, owner.policy)
    if schema.extends is not None:
        _add_reference(target, schema.extends)
    if schema.projection is not None:
        for policy in schema.projection.policies or []:
            _add_reference(target, policy)
        if ir is None:
            _add_reference(target, schema.projection.source)
    if ir is None:
        for field in schema.fields.values():
            _field_refs(field, target)
        return
    # Templates see a schema's effective fields: local, projected and inherited. Each of those
    # references what its field references, so imports cover inherited fields too.
    for _name, field in effective_fields(ir, schema_ref.removeprefix("#/schemas/")):
        _field_refs(field, target)


def _property_refs(item: PropertyDefinitionBase, target: set[SubjectIdentity]) -> None:
    if item.deprecated is not None and item.deprecated.replaced_by is not None:
        _add_reference(target, item.deprecated.replaced_by)

    if isinstance(item, TemporalProperty):
        if item.point is not None:
            _add_reference(target, item.point)
        if item.range is not None:
            _temporal_value_refs(item.range.min, target)
            _temporal_value_refs(item.range.max, target)
    elif isinstance(item, CompositeProperty):
        for field in item.fields.values():
            _add_raw_ref(target, field.ref)
        for expression in item.invariants:
            _add_reference(target, expression)
    elif isinstance(item, UnionProperty):
        for value in item.members.values():
            _type_expression_refs(value, target)
    elif isinstance(item, RecordProperty):
        _type_expression_refs(item.keys, target)
        _type_expression_refs(item.values, target)
    elif isinstance(item, TupleProperty):
        for value in item.items:
            _type_expression_refs(value, target)
    elif isinstance(item, GenericDefinitionProperty):
        _type_expression_refs(item.value, target)
    elif isinstance(item, GenericApplicationProperty):
        _add_raw_ref(target, item.target)
        for value in item.arguments:
            _type_expression_refs(value, target)
    elif isinstance(item, (EnumProperty, LiteralProperty)):
        return


def _policy_refs(policy: Policy, target: set[SubjectIdentity]) -> None:
    if policy.rule is not None:
        _add_reference(target, policy.rule)
    if policy.decides is not None:
        _add_reference(target, policy.decides)
    for included in policy.includes or []:
        _add_reference(target, included)
    if policy.context is not None:
        for value in (policy.context.requires or {}).values():
            _add_reference(target, value)
        for value in (policy.context.provides or {}).values():
            _add_reference(target, value)


def _failure_refs(failure: Failure, target: set[SubjectIdentity]) -> None:
    if failure.payload is not None:
        _type_expression_refs(failure.payload, target)


def _event_refs(event: Event, target: set[SubjectIdentity]) -> None:
    if event.payload is not None:
        _add_reference(target, event.payload)
    if event.live is not None:
        for policy in event.live.access().policy_refs():
            _add_reference(target, policy)
    for listener in event.listeners:
        if isinstance(listener, EventOperationListener):
            _add_reference(target, listener.operation)
        elif isinstance(listener, EventWorkflowListener):
            _add_reference(target, listener.workflow)


def _query_schema_refs(query: Query, target: set[SubjectIdentity]) -> None:
    """The stored schemas a query reads: its root and every relation or column it walks."""

    def column(item: QueryColumn) -> None:
        for relation in item.path:
            _add_schema_field_ref(target, relation.field)
        _add_schema_field_ref(target, item.field)

    def predicates(items: list[QueryPredicate]) -> None:
        for predicate in leaf_conditions(items):
            column(predicate.column)

    def selections(items: dict[str, QuerySelection]) -> None:
        for selection in items.values():
            if isinstance(selection, QueryExpressionSelection):
                _add_reference(target, selection.rule)
                _add_reference(target, selection.value)
            elif isinstance(selection, QueryFieldSelection):
                column(selection.column)
            elif isinstance(selection, QueryRelatedSelection):
                for relation in selection.path:
                    _add_schema_field_ref(target, relation.field)
                for order in selection.order:
                    column(order.column)
                selections(selection.select)
            else:
                for relation in selection.path:
                    _add_schema_field_ref(target, relation.field)
                if isinstance(selection, QueryAggregateSelection):
                    _add_schema_field_ref(target, selection.field)
                predicates(selection.where)

    _add_reference(target, query.root)
    for rule in query.rules:
        _add_reference(target, rule)
    predicates(query.where)
    selections(query.select)
    for order in query.order:
        column(order.column)


def _operation_refs(
    operation: Operation,
    target: set[SubjectIdentity],
    *,
    operation_ref: str,
    ir: DryvIR | None = None,
) -> None:
    if operation.query is not None and ir is not None:
        bound = ir.queries.get(operation.query.query.ref.removeprefix("#/queries/"))
        if isinstance(bound, TransactionQuery):
            _add_reference(target, bound.input)
            _add_reference(target, bound.output)
            for ref in transaction_operations(bound):
                target.add(SubjectIdentity(subject="operation", ref=ref))
        elif bound is not None:
            _query_schema_refs(bound, target)
    for _, value in operation.value_refs():
        _add_reference(target, value)
    for failure in operation.failures:
        _add_reference(target, failure)
    for event in operation.emits:
        _add_reference(target, event)
    for policy in operation.access.policy_refs():
        _add_reference(target, policy)
    for invalidated in operation.execution.invalidates:
        _add_reference(target, invalidated)
    if (
        operation.execution.idempotency is not None
        and operation.execution.idempotency.key != "client"
    ):
        _add_operation_port_ref(
            target,
            operation.execution.idempotency.key,
            owning_operation=operation_ref,
        )
    exposure = operation.facets.http
    if exposure is not None:
        for input_binding in exposure.inputs:
            _add_operation_port_ref(
                target,
                input_binding.port,
                owning_operation=operation_ref,
            )
        for output_binding in exposure.outputs:
            _add_operation_port_ref(
                target,
                output_binding.port,
                owning_operation=operation_ref,
            )
        for http_failure in exposure.failures:
            _add_reference(target, http_failure.failure)


def _bound_field_refs(operation: Operation, target: set[SubjectIdentity], ir: DryvIR) -> None:
    """Binding one field of an input schema needs that field's type where the request is built or read."""
    exposure = operation.facets.http
    if exposure is None or operation.input is None or operation.input.schema_ is None:
        return
    bound = {item.port.field for item in exposure.inputs}
    schema = operation.input.schema_.ref.removeprefix("#/schemas/")
    for name, field in effective_fields(ir, schema) if schema in ir.schemas else ():
        if name in bound:
            _add_raw_ref(target, field.ref)


def _emitted_payload_refs(operation: Operation, target: set[SubjectIdentity], ir: DryvIR) -> None:
    """An emitter or subscriber names the payload type, so it is a dependency too."""
    for event in operation.emits:
        emitted = ir.events.get(event.ref.removeprefix("#/events/"))
        if emitted is not None and emitted.payload is not None:
            _add_reference(target, emitted.payload)


def _workflow_source_refs(
    source: WorkflowInputSource | StepOutputSource | EventPayloadSource,
    target: set[SubjectIdentity],
    *,
    workflow_ref: str,
) -> None:
    if isinstance(source, WorkflowInputSource):
        _add_workflow_owned_ref(target, source.port, owning_workflow=workflow_ref)
    elif isinstance(source, (StepOutputSource, EventPayloadSource)):
        _add_workflow_owned_ref(target, source.step, owning_workflow=workflow_ref)


def _workflow_refs(
    workflow: Workflow,
    target: set[SubjectIdentity],
    ir: DryvIR | None,
    *,
    workflow_ref: str,
) -> None:
    for port in (*workflow.inputs, *workflow.outputs):
        _add_reference(target, port.value)
    _add_workflow_owned_ref(target, workflow.start, owning_workflow=workflow_ref)
    for step in workflow.steps.values():
        if isinstance(step, (OperationStep, WorkflowStep)):
            _add_reference(
                target, step.operation if isinstance(step, OperationStep) else step.workflow
            )
            bindings = list(step.inputs)
            if step.compensation is not None:
                _add_reference(target, step.compensation.operation)
                bindings.extend(step.compensation.inputs)
            for step_binding in bindings:
                _workflow_source_refs(step_binding.source, target, workflow_ref=workflow_ref)
        elif isinstance(step, WaitStep):
            _add_reference(target, step.event)
            if ir is not None:
                event = ir.events.get(step.event.ref.removeprefix("#/events/"))
                if event is not None and event.payload is not None:
                    _add_reference(target, event.payload)
            for key in step.correlation:
                _workflow_source_refs(key.source, target, workflow_ref=workflow_ref)
    for transition in workflow.transitions:
        _add_workflow_owned_ref(target, transition.from_ref, owning_workflow=workflow_ref)
        _add_workflow_owned_ref(target, transition.to, owning_workflow=workflow_ref)
        if transition.when is not None:
            _add_reference(target, transition.when)
    for output_binding in workflow.output_bindings:
        _add_workflow_owned_ref(
            target,
            output_binding.target,
            owning_workflow=workflow_ref,
        )
        _workflow_source_refs(
            output_binding.source,
            target,
            workflow_ref=workflow_ref,
        )


def _add_port_value_ref(
    target: set[SubjectIdentity], reference: OperationPortRef, ir: DryvIR | None
) -> None:
    """The value a part shows or fills: the schema or property behind the port."""
    if ir is None:
        return
    value = _resolve_operation_port(ir, reference)
    if value is not None:
        _add_reference(target, value)


def _part_refs(part: Part, target: set[SubjectIdentity], ir: DryvIR | None = None) -> None:
    if isinstance(part, PresentPart):
        _add_operation_port_ref(target, part.source.port)
        _add_port_value_ref(target, part.source.port, ir)
        for present_binding in part.context or []:
            _add_operation_port_ref(target, present_binding.target)
            _add_view_context_ref(target, present_binding.source)
    elif isinstance(part, CollectPart):
        _add_operation_port_ref(target, part.target.port)
        _add_port_value_ref(target, part.target.port, ir)
        for collect_binding in part.target.context or []:
            _add_view_context_ref(target, collect_binding.source)
    elif isinstance(part, InvokePart):
        _add_reference(target, part.operation)
        for invoke_binding in part.context or []:
            _add_operation_port_ref(target, invoke_binding.target)
            _add_view_context_ref(target, invoke_binding.source)


def _view_refs(view: View, target: set[SubjectIdentity], ir: DryvIR | None = None) -> None:
    for value in view.context.values():
        _add_reference(target, value)
    for part in view.parts.values():
        _part_refs(part, target, ir)
    for presentation in view.presentations.values():
        _add_reference(target, presentation.surface)


def semantic_references(
    subject: IndexedSemanticSubject,
    ir: DryvIR | None = None,
    *,
    queries: bool = False,
) -> tuple[SubjectIdentity, ...]:
    """Subjects this subject refers to. With the IR, projections resolve their copied fields.

    ``queries`` adds the stored schemas an operation's bound query reads: an indirect dependency,
    so only transitive reach asks for it.
    """

    target: set[SubjectIdentity] = set()
    item = subject.item
    kind = subject.identity.subject

    if kind.startswith("property.") and isinstance(item, PropertyDefinitionBase):
        _property_refs(item, target)
    elif kind == "schema" and isinstance(item, Schema):
        _schema_refs(item, target, ir=ir, schema_ref=subject.identity.ref)
    elif kind == "expression" and isinstance(item, Expression):
        _expression_value_refs(item.value, target)
    elif kind == "policy" and isinstance(item, Policy):
        _policy_refs(item, target)
    elif kind == "failure" and isinstance(item, Failure):
        _failure_refs(item, target)
    elif kind == "event" and isinstance(item, Event):
        _event_refs(item, target)
    elif kind == "operation" and isinstance(item, Operation):
        _operation_refs(
            item, target, operation_ref=subject.identity.ref, ir=ir if queries else None
        )
        if ir is not None:
            if item.scope:
                for binding in item.scope.bindings:
                    source = binding.source
                    policy = ir.policies.get(source.policy.ref.removeprefix("#/policies/"))
                    if policy and policy.context and policy.context.provides:
                        provided = policy.context.provides.get(source.name)
                        if provided:
                            _add_reference(target, provided)
            _bound_field_refs(item, target, ir)
            _emitted_payload_refs(item, target, ir)
    elif kind == "view" and isinstance(item, View):
        _view_refs(item, target, ir)
    elif kind == "view.part" and isinstance(item, (PresentPart, CollectPart, InvokePart)):
        _part_refs(item, target, ir)
    elif kind == "workflow" and isinstance(item, Workflow):
        _workflow_refs(item, target, ir, workflow_ref=subject.identity.ref)

    return tuple(sorted(target, key=lambda identity: identity.sort_key))
