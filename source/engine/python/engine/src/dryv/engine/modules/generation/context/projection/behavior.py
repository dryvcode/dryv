from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Event, Failure, Operation, Policy
from dryv.engine.contracts.semantic.behavior.workflows import Workflow
from dryv.engine.contracts.semantic.definitions.expressions import Expression
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .behavior_workflow import BehaviorWorkflowProjector
from .models import ProjectedObject
from .requests import RequestedField, RequestedRoot
from .session_error import ContextProjectionError


class BehaviorProjector(BehaviorWorkflowProjector):
    def project_subject(
        self,
        identity: SubjectIdentity,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        item = self.session.semantic.selection.resolve(identity).item
        if identity.subject == "expression" and isinstance(item, Expression):
            return self.project_expression_value(identity, item, request)
        if identity.subject == "policy" and isinstance(item, Policy):
            return self.project_policy(identity, item, request)
        if identity.subject == "failure" and isinstance(item, Failure):
            return self.project_failure(identity, item, request)
        if identity.subject == "event" and isinstance(item, Event):
            return self.project_event(identity, item, request)
        if identity.subject == "operation" and isinstance(item, Operation):
            return self.project_operation(identity, item, request)
        if identity.subject == "workflow" and isinstance(item, Workflow):
            return self.project_workflow(identity, item, request)
        raise ContextProjectionError(
            "context.projection.subject_unsupported",
            f"behavior subject {identity.subject!r} is unsupported",
        )
