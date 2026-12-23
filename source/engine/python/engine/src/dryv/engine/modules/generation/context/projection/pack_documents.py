"""Project typed plan documents using one context shape for both inventories."""

import json

from dryv.engine.contracts.generation.delivery import DeliveryPlan, Responsibility
from dryv.engine.contracts.generation.execution import ExecutionDocument, ExecutionPlan
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.execution.planning import execution_plan, plan_digest
from dryv.engine.modules.generation.fingerprints import digest_value
from dryv.engine.modules.generation.persistence.data_steps import require_transaction_support

from .application_scope import active_application
from .models import ProjectedField, ProjectedNull, ProjectedObject, ProjectedScalar
from .planning_values import _object
from .requests import RequestedField, requested_children
from .session import ProjectionSession
from .session_error import ContextProjectionError


def project_document(
    session: ProjectionSession, child: RequestedField
) -> ProjectedObject | ProjectedNull:
    if child.name == "delivery":
        name = session.pack.activation
        application_scope = session.usage.application_for_pack(name)
        source = session.usage.pack_authoring_source_name(session.usage.packs[name])
        ref = application_scope.application.ref if application_scope else ""
        delivery = next(
            (
                item
                for item in session.plan.deliveries
                if item.application == ref and item.source == source
            ),
            None,
        )
        if delivery is None:
            return ProjectedNull()
        values = {
            "document": delivery.model_dump_json(),
            "schema_document": json.dumps(DeliveryPlan.model_json_schema(), sort_keys=True),
            "record_schema_document": json.dumps(
                Responsibility.model_json_schema(), sort_keys=True
            ),
            "digest": digest_value(delivery.model_dump(mode="json")),
        }
    else:
        application, _ = active_application(session)
        try:
            plan = execution_plan(session.ir, application)
            require_transaction_support(
                [item.persistence for item in plan.operations.values() if item.persistence],
                session.pack_document.capabilities,
                "execution pack",
            )
        except ValueError as error:
            raise ContextProjectionError("execution.invalid", str(error)) from error
        values = {
            "document": plan.model_dump_json(by_alias=True),
            "schema_document": json.dumps(
                ExecutionPlan.model_json_schema(by_alias=True), sort_keys=True
            ),
            "record_schema_document": json.dumps(
                ExecutionDocument.model_json_schema(by_alias=True), sort_keys=True
            ),
            "digest": plan_digest(plan),
        }
    return _object(
        [
            ProjectedField(item.name, ProjectedScalar(values[item.name]))
            for item in requested_children(child, ContextTypeRef("execution"))
        ]
    )
