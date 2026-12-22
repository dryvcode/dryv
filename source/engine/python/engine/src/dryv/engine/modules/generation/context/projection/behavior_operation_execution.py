from __future__ import annotations

from typing import get_args

from dryv.engine.contracts.semantic.behavior.operations import (
    Audit,
    AuditField,
    BackgroundJob,
    Cache,
    Idempotency,
    JobState,
    Operation,
    PolicyProvidedValueRef,
    RateLimit,
    Retry,
    Transaction,
    TrustedKey,
)
from dryv.engine.contracts.semantic.behavior.streams import StreamLimits
from dryv.engine.contracts.semantic.foundation.refs import OperationPortRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.semantic.cache import invalidated_reads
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
            elif child.name == "job":
                fields.append(
                    ProjectedField(
                        "job",
                        ProjectedNull()
                        if execution.job is None
                        else self._job(execution.job, child),
                    )
                )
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
            elif child.name == "rate_limits":
                fields.append(
                    ProjectedField(
                        "rate_limits",
                        ProjectedCollection(
                            tuple(self._rate_limit(item, child) for item in execution.rate_limits)
                        ),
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
            elif child.name == "approval":
                fields.append(
                    ProjectedField(
                        "approval",
                        ProjectedCollection(
                            tuple(
                                self.project_operation_port_link(port, child)
                                for port in execution.approval or ()
                            )
                        ),
                    )
                )
            elif child.name == "expiry":
                fields.append(
                    ProjectedField(
                        "expiry",
                        ProjectedNull()
                        if execution.expiry is None
                        else self._seconds(execution.expiry.seconds, child),
                    )
                )
            elif child.name == "stream":
                fields.append(
                    ProjectedField(
                        "stream",
                        ProjectedNull()
                        if execution.stream is None
                        else self._stream(execution.stream, child),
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
                                project_semantic_link(semantic_link_source(ref), child, self.names)
                                for ref in invalidated_reads(self.session.ir, source)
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
            elif child.name == "trusted":
                value = source.key.trusted if isinstance(source.key, TrustedKey) else None
                fields.append(ProjectedField("trusted", _optional(value)))
            elif child.name == "key":
                fields.append(
                    ProjectedField(
                        "key",
                        ProjectedNull()
                        if isinstance(source.key, TrustedKey)
                        else self.project_operation_port_link(source.key, child),
                    )
                )
        return _object(fields)

    def _cache(self, source: Cache, request: RequestedField) -> ProjectedObject:
        return _object(
            [
                ProjectedField("ttl", self._seconds(source.ttl.seconds, child))
                if child.name == "ttl"
                else ProjectedField("shared", ProjectedScalar(source.shared))
                for child in requested_children(request, ContextTypeRef("operation-cache"))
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
            elif child.name == "growth":
                fields.append(ProjectedField("growth", _optional(source.growth)))
            elif child.name == "ceiling":
                fields.append(
                    ProjectedField(
                        "ceiling",
                        ProjectedNull()
                        if source.ceiling is None
                        else self._seconds(source.ceiling.seconds, child),
                    )
                )
            elif child.name == "deadline":
                fields.append(ProjectedField("deadline", _optional(source.deadline)))
        return _object(fields)

    def _stream(self, source: StreamLimits, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("stream-limits")):
            if child.name == "idle":
                fields.append(
                    ProjectedField(
                        "idle",
                        ProjectedNull()
                        if source.idle is None
                        else self._seconds(source.idle.seconds, child),
                    )
                )
            elif child.name == "resume":
                resume = source.resume
                resume_fields: list[ProjectedField] = []
                if resume is not None:
                    for item in requested_children(child, ContextTypeRef("stream-resume")):
                        if item.name == "kind":
                            resume_fields.append(
                                ProjectedField("kind", ProjectedScalar(resume.kind))
                            )
                        elif item.name == "cursor":
                            resume_fields.append(ProjectedField("cursor", _optional(resume.cursor)))
                fields.append(
                    ProjectedField(
                        "resume", ProjectedNull() if resume is None else _object(resume_fields)
                    )
                )
            elif child.name in {
                "message_bytes",
                "messages",
                "buffer",
                "pressure",
                "half_close",
                "partial",
            }:
                fields.append(ProjectedField(child.name, _optional(getattr(source, child.name))))
        return _object(fields)

    def _policy_source(
        self, source: PolicyProvidedValueRef, child: RequestedField
    ) -> ProjectedObject:
        source_fields: list[ProjectedField] = []
        for requested in requested_children(child, ContextTypeRef("operation-scope-source")):
            if requested.name == "policy":
                source_fields.append(
                    ProjectedField(
                        "policy",
                        project_semantic_link(
                            semantic_link_source(source.policy.ref),
                            requested,
                            self.names,
                        ),
                    )
                )
            elif requested.name == "name":
                source_fields.append(
                    ProjectedField("name", self.names.project(source.name, requested))
                )
            elif requested.name == "value":
                policy_name = source.policy.ref.removeprefix("#/policies/")
                policy = self.session.ir.policies.get(policy_name)
                provided = (
                    None
                    if policy is None or policy.context is None or policy.context.provides is None
                    else policy.context.provides.get(source.name)
                )
                if provided is None:
                    raise ContextProjectionError(
                        "context.projection.scope_source_missing",
                        f"Policy {source.policy.ref!r} does not provide {source.name!r}",
                    )
                source_fields.append(
                    ProjectedField("value", self.semantic.project_value_ref(provided, requested))
                )
        return _object(source_fields)

    def _idempotency(
        self,
        source: Idempotency | None,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-idempotency")):
            if child.name == "key":
                value = (
                    ProjectedNull()
                    if source is None or source.key == "client"
                    else self.project_operation_port_link(source.key, child)
                )
                fields.append(ProjectedField("key", value))
            elif child.name == "client":
                fields.append(
                    ProjectedField(
                        "client", ProjectedScalar(source is not None and source.key == "client")
                    )
                )
            elif child.name == "caller":
                fields.append(
                    ProjectedField(
                        "caller",
                        ProjectedScalar(source is not None and source.boundary == "caller"),
                    )
                )
            elif child.name == "tenant":
                fields.append(
                    ProjectedField(
                        "tenant",
                        ProjectedNull()
                        if source is None or source.boundary == "caller"
                        else self._policy_source(source.boundary, child),
                    )
                )
            elif child.name == "retention":
                fields.append(
                    ProjectedField(
                        "retention",
                        ProjectedNull()
                        if source is None
                        else self._seconds(source.retention.seconds, child),
                    )
                )
        return _object(fields)

    def _job(self, job: BackgroundJob, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-job")):
            if child.name == "states":
                fields.append(
                    ProjectedField(
                        "states",
                        ProjectedCollection(
                            tuple(ProjectedScalar(state) for state in get_args(JobState))
                        ),
                    )
                )
            elif child.name in {"inspect", "cancel", "recovery", "progress"}:
                fields.append(ProjectedField(child.name, ProjectedScalar(getattr(job, child.name))))
            else:
                self._unsupported("OperationJobContext", child.name)
        return _object(fields)

    def _audit(self, source: Audit | None, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-audit")):
            if child.name == "required":
                fields.append(
                    ProjectedField("required", _optional(source.required if source else None))
                )
            elif child.name == "fields":
                names = get_args(AuditField) if source and source.required else ()
                fields.append(
                    ProjectedField(
                        "fields",
                        ProjectedCollection(tuple(ProjectedScalar(name) for name in names)),
                    )
                )
            else:
                self._unsupported("OperationAuditContext", child.name)
        return _object(fields)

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
