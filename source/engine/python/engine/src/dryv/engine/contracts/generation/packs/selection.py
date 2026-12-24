from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Self, TypeAlias, get_args

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.behavior.operations import EventRole as _SemanticEventRole
from dryv.engine.contracts.semantic.behavior.operations import (
    OperationRole as _SemanticOperationRole,
)
from dryv.engine.contracts.semantic.behavior.operations import PolicyRole as _SemanticPolicyRole
from dryv.engine.contracts.semantic.behavior.workflows import WorkflowRole as _SemanticWorkflowRole
from dryv.engine.contracts.semantic.common import ContractModel
from dryv.engine.contracts.semantic.definitions.schemas import SchemaRole as _SemanticSchemaRole
from dryv.engine.contracts.semantic.interfaces.experience import ViewRole as _SemanticViewRole

SelectionSubject: TypeAlias = Literal[
    "property.primitive",
    "property.enum",
    "property.composite",
    "property.literal",
    "property.union",
    "property.record",
    "property.tuple",
    "property.generic",
    "property.temporal",
    "schema",
    "expression",
    "policy",
    "failure",
    "event",
    "operation",
    "view",
    "view.part",
    "workflow",
    "surface",
]
SelectionScope: TypeAlias = Literal[
    "each",
    "all",
    "collects.scope",
    "collects.feature",
    "collects.group",
]
FilterClassifier: TypeAlias = Literal["tags", "role", "facet", "kind"]
SchemaRole: TypeAlias = _SemanticSchemaRole
OperationRole: TypeAlias = _SemanticOperationRole
SelectionRole: TypeAlias = (
    _SemanticSchemaRole
    | _SemanticOperationRole
    | _SemanticViewRole
    | _SemanticPolicyRole
    | _SemanticEventRole
    | _SemanticWorkflowRole
)
SchemaFacet: TypeAlias = Literal["storage"]
OperationFacet: TypeAlias = Literal["http", "websocket", "rpc", "schedule"]
SelectionFacet: TypeAlias = SchemaFacet | OperationFacet
SurfaceKind: TypeAlias = Literal["web", "mobile", "desktop", "cli", "embedded"]
RoleValue: TypeAlias = SelectionRole | list[SelectionRole]
FacetValue: TypeAlias = SelectionFacet | list[SelectionFacet]
KindValue: TypeAlias = SurfaceKind | list[SurfaceKind]

# Classifier vocabularies per subject. Roles come from the semantic contracts (decision 0012),
# so the pack contract can never offer a role the Runtime IR cannot represent.
SUBJECT_ROLES: dict[str, frozenset[str]] = {
    "schema": frozenset(get_args(_SemanticSchemaRole)),
    "operation": frozenset(get_args(_SemanticOperationRole)),
    "view": frozenset(get_args(_SemanticViewRole)),
    "policy": frozenset(get_args(_SemanticPolicyRole)),
    "event": frozenset(get_args(_SemanticEventRole)),
    "workflow": frozenset(get_args(_SemanticWorkflowRole)),
}
SUBJECT_FACETS: dict[str, frozenset[str]] = {
    "schema": frozenset(get_args(SchemaFacet)),
    "operation": frozenset(get_args(OperationFacet)),
}
SUBJECT_KINDS: dict[str, frozenset[str]] = {"surface": frozenset(get_args(SurfaceKind))}


def selection_filter_classifiers(subject: SelectionSubject) -> tuple[FilterClassifier, ...]:
    classifiers: list[FilterClassifier] = ["tags"]
    if subject in SUBJECT_ROLES:
        classifiers.append("role")
    if subject in SUBJECT_FACETS:
        classifiers.append("facet")
    if subject in SUBJECT_KINDS:
        classifiers.append("kind")
    return tuple(classifiers)


def _values(value: str | Sequence[str] | None) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, str):
        return {value}
    return set(value)


class SelectionFilterClause(ContractModel):
    relayed: bool | None = None
    background: bool | None = None
    persistent: bool | None = None
    live: bool | None = None
    file: bool | None = None
    present_nullable: bool | None = None
    bounded_items: bool | None = None
    durable: bool | None = None
    tags: list[str] | None = None
    role: RoleValue | None = None
    facet: FacetValue | None = None
    kind: KindValue | None = None

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("tags filter must contain at least one tag")
        if any(not tag for tag in value):
            raise ValueError("tags filter must not contain empty values")
        if len(value) != len(set(value)):
            raise ValueError("tags filter values must be unique")
        return value

    @field_validator("role", "facet", "kind")
    @classmethod
    def validate_classifier_list(
        cls,
        value: RoleValue | FacetValue | KindValue | None,
    ) -> RoleValue | FacetValue | KindValue | None:
        if isinstance(value, list):
            if not value:
                raise ValueError("classifier lists must not be empty")
            if len(value) != len(set(value)):
                raise ValueError("classifier values must be unique")
        return value

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if (
            self.relayed is None
            and self.background is None
            and self.persistent is None
            and self.live is None
            and self.file is None
            and self.present_nullable is None
            and self.bounded_items is None
            and self.durable is None
            and self.tags is None
            and self.role is None
            and self.facet is None
            and self.kind is None
        ):
            raise ValueError("selection filter clause must define at least one classifier")
        return self


class SelectionFilter(ContractModel):
    all: SelectionFilterClause | None = None
    any: SelectionFilterClause | None = None
    not_: SelectionFilterClause | None = Field(
        default=None, validation_alias="not", serialization_alias="not"
    )

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if self.all is None and self.any is None and self.not_ is None:
            raise ValueError("selection filter must define all, any, or not")
        return self

    def clauses(self) -> tuple[SelectionFilterClause, ...]:
        return tuple(value for value in (self.all, self.any, self.not_) if value is not None)


class Selection(ContractModel):
    subject: SelectionSubject
    filter: SelectionFilter | None = None
    scope: SelectionScope

    @model_validator(mode="after")
    def validate_subject_classifiers(self) -> Self:
        if self.filter is None:
            return self
        for clause in self.filter.clauses():
            if clause.durable is not None and self.subject != "workflow":
                raise ValueError("only a workflow can be a durable workflow root")
            if clause.persistent is not None and self.subject != "operation":
                raise ValueError("only an operation can have a persistence plan")
            if clause.live is not None and self.subject != "event":
                raise ValueError("live delivery requires an event")
            if clause.file is not None and self.subject != "property.primitive":
                raise ValueError("file selection requires a primitive")
            if (
                clause.present_nullable is not None or clause.bounded_items is not None
            ) and self.subject != "schema":
                raise ValueError("field constraints require a schema")
            if clause.background is not None and self.subject != "operation":
                raise ValueError("only an operation can declare a background job")
            if clause.relayed is not None and self.subject != "operation":
                raise ValueError("only an operation can be relayed")
            for label, values, table in (
                ("role", _values(clause.role), SUBJECT_ROLES),
                ("facet", _values(clause.facet), SUBJECT_FACETS),
                ("kind", _values(clause.kind), SUBJECT_KINDS),
            ):
                allowed = table.get(self.subject, frozenset())
                unsupported = values - allowed
                if unsupported:
                    raise ValueError(
                        f"{self.subject} selections do not support {label} "
                        f"{', '.join(sorted(unsupported))}"
                    )
        return self
