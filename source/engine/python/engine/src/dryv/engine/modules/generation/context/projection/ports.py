from __future__ import annotations

from typing import Protocol

from dryv.engine.contracts.semantic.definitions.constraints import TemporalDuration
from dryv.engine.contracts.semantic.definitions.expressions import Expression
from dryv.engine.contracts.semantic.definitions.schemas import FieldArray
from dryv.engine.contracts.semantic.definitions.types import TypeExpression
from dryv.engine.contracts.semantic.foundation.refs import OperationPortRef, PolicyRef, ValueRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .models import ProjectedObject
from .requests import RequestedField


class BehaviorProjectionPort(Protocol):
    def project_expression_value(
        self,
        identity: SubjectIdentity,
        source: Expression,
        request: RequestedField,
    ) -> ProjectedObject: ...

    def project_policy_ref(
        self,
        source: PolicyRef,
        request: RequestedField,
    ) -> ProjectedObject: ...

    def project_operation_port_link(
        self,
        source: OperationPortRef,
        request: RequestedField,
    ) -> ProjectedObject: ...


class PlanningProjectionPort(Protocol):
    def project_generated(
        self,
        subject_ref: str | None,
        request: RequestedField,
    ) -> ProjectedObject: ...


class SemanticProjectionPort(Protocol):
    def project_array_bounds(
        self,
        source: FieldArray,
        request: RequestedField,
    ) -> ProjectedObject: ...

    def project_duration(
        self,
        source: TemporalDuration,
        request: RequestedField,
    ) -> ProjectedObject: ...

    def project_type(
        self,
        source: TypeExpression,
        request: RequestedField,
    ) -> ProjectedObject: ...

    def project_value_ref(
        self,
        source: ValueRef,
        request: RequestedField,
    ) -> ProjectedObject: ...
