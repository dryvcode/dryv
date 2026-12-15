from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import (
    Audit,
    Cache,
    Idempotency,
    Operation,
    RateLimit,
    Retry,
    Transaction,
)
from dryv.engine.contracts.semantic.foundation.refs import OperationPortRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.semantic.operations import operation_port_value

from .behavior_base import _object, _optional
from .behavior_events import BehaviorEventProjector
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children
from .session_error import ContextProjectionError


class BehaviorOperationExecutionProjector(BehaviorEventProjector):
    def _project_execution(
        self,
        source: Operation,
        request: RequestedField,
    ) -> ProjectedObject:
        execution = source.execution
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-execution")):
            if child.name == "mode":
                fields.append(ProjectedField("mode", ProjectedScalar(execution.mode)))
            elif child.name == "timeout":
                fields.append(
                    ProjectedField(
                        "timeout",
                        self._seconds(
                            execution.timeout.seconds if execution.timeout is not None else None,
                            child,
                        ),
                    )
                )
            elif child.name == "rate_limit":
                fields.append(
                    ProjectedField(
                        "rate_limit",
                        ProjectedNull()
                        if execution.rate_limit is None
                        else self._rate_limit(execution.rate_limit, child),
                    )
                )
            elif child.name == "cache":
                fields.append(
                    ProjectedField(
                        "cache",
                        ProjectedNull()
                        if execution.cache is None
                        else self._cache(execution.cache, child),
                    )
                )
            elif child.name == "transaction":
                fields.append(
                    ProjectedField(
                        "transaction",
                        self._transaction(execution.transaction, child),
                    )
                )
            elif child.name == "retry":
                fields.append(
                    ProjectedField(
                        "retry",
                        ProjectedNull()
                        if execution.retry is None
                        else self._retry(execution.retry, child),
                    )
                )
            elif child.name == "idempotency":
                fields.append(
                    ProjectedField(
                        "idempotency",
                        self._idempotency(execution.idempotency, child),
                    )
                )
            elif child.name == "audit":
                fields.append(ProjectedField("audit", self._audit(execution.audit, child)))
            elif child.name == "invalidates":
                fields.append(
                    ProjectedField(
                        "invalidates",
                        ProjectedCollection(
                            tuple(
                                project_semantic_link(
                                    semantic_link_source(item.ref), child, self.names
                                )
                                for item in execution.invalidates
                            )
                        ),
                    )
                )
        return _object(fields)

    def _seconds(
        self,
        seconds: int | None,
        request: RequestedField,
    ) -> ProjectedObject:
        return _object(
            [
                ProjectedField("seconds", _optional(seconds))
                for child in requested_children(request, ContextTypeRef("seconds"))
                if child.name == "seconds"
            ]
        )

    def _rate_limit(
        self,
        source: RateLimit,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("rate-limit")):
            if child.name == "limit":
                fields.append(ProjectedField("limit", ProjectedScalar(source.limit)))
            elif child.name == "window":
                fields.append(ProjectedField("window", self._seconds(source.window.seconds, child)))
        return _object(fields)

    def _cache(self, source: Cache, request: RequestedField) -> ProjectedObject:
        return _object(
            [
                ProjectedField("ttl", self._seconds(source.ttl.seconds, child))
                for child in requested_children(request, ContextTypeRef("operation-cache"))
                if child.name == "ttl"
            ]
        )

    def _transaction(
        self,
        source: Transaction | None,
        request: RequestedField,
    ) -> ProjectedObject:
        return _object(
            [
                ProjectedField(
                    "required",
                    _optional(source.required if source is not None else None),
                )
                for child in requested_children(request, ContextTypeRef("operation-transaction"))
                if child.name == "required"
            ]
        )

    def _retry(self, source: Retry, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("retry")):
            if child.name == "attempts":
                fields.append(ProjectedField("attempts", ProjectedScalar(source.max_attempts)))
            elif child.name == "backoff":
                fields.append(
                    ProjectedField(
                        "backoff",
                        ProjectedNull()
                        if source.backoff is None
                        else self._seconds(source.backoff.seconds, child),
                    )
                )
        return _object(fields)

    def _idempotency(
        self,
        source: Idempotency | None,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-idempotency")):
            if child.name == "key":
                fields.append(
                    ProjectedField(
                        "key",
                        ProjectedNull()
                        if source is None
                        else self.project_operation_port_link(source.key, child),
                    )
                )
        return _object(fields)

    def _audit(self, source: Audit | None, request: RequestedField) -> ProjectedObject:
        return _object(
            [
                ProjectedField(
                    "required",
                    _optional(source.required if source is not None else None),
                )
                for child in requested_children(request, ContextTypeRef("operation-audit"))
                if child.name == "required"
            ]
        )

    def project_operation_port_link(
        self,
        source: OperationPortRef,
        request: RequestedField,
    ) -> ProjectedObject:
        operation = self._operation(source.ref)
        value = operation_port_value(self.session.ir, operation, source)
        name = source.direction if source.field is None else source.field
        if source.path:
            name = source.path[-1]
        if value is None:
            raise ContextProjectionError(
                "context.projection.port_missing",
                f"operation port {source.ref!r} {source.direction} {source.field or ''} is unavailable",
            )
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-port-link")):
            if child.name == "operation":
                fields.append(
                    ProjectedField(
                        "operation",
                        project_semantic_link(semantic_link_source(source.ref), child, self.names),
                    )
                )
            elif child.name == "direction":
                fields.append(ProjectedField("direction", ProjectedScalar(source.direction)))
            elif child.name == "field":
                fields.append(
                    ProjectedField(
                        "field",
                        ProjectedNull()
                        if source.field is None
                        else self.names.project(source.field, child),
                    )
                )
            elif child.name == "path":
                fields.append(
                    ProjectedField(
                        "path",
                        ProjectedCollection(
                            tuple(self.names.project(item, child) for item in source.path or ())
                        ),
                    )
                )
            elif child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
            elif child.name == "value":
                fields.append(
                    ProjectedField("value", self.semantic.project_value_ref(value, child))
                )
        return _object(fields)

    def _operation(self, ref: str) -> Operation:
        key = ref.removeprefix("#/operations/")
        source = self.session.ir.operations.get(key)
        if source is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"operation reference {ref!r} does not resolve",
            )
        return source
