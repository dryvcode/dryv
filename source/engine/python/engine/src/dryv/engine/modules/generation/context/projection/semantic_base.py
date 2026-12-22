from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

from dryv.engine.contracts.generation.context.values import PropertyValueKind
from dryv.engine.contracts.generation.packs import SelectionSubject
from dryv.engine.contracts.semantic.common import CanonicalValue
from dryv.engine.contracts.semantic.definitions.constraints import PatternConstraint
from dryv.engine.contracts.semantic.definitions.expressions import Expression
from dryv.engine.contracts.semantic.definitions.properties import (
    PropertyDefinition,
    PropertyDefinitionBase,
)
from dryv.engine.contracts.semantic.definitions.schemas import FieldArray, FieldReference, Schema
from dryv.engine.contracts.semantic.foundation.common import SemanticMetadata
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .naming import NameProjector
from .ports import BehaviorProjectionPort, PlanningProjectionPort
from .requests import RequestedField, RequestedRoot, requested_children
from .session import ProjectionSession
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _strings(values: Sequence[str]) -> ProjectedCollection:
    return ProjectedCollection(tuple(ProjectedScalar(value) for value in values))


def _optional_scalar(value: str | int | float | bool | None) -> ProjectedValue:
    return ProjectedNull() if value is None else ProjectedScalar(value)


def json_text(value: object) -> str:
    """A canonical value as JSON text: a literal any JSON-compatible target can embed."""
    if isinstance(value, CanonicalValue):
        value = value.root
    return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))


def project_canonical_value(value: object) -> ProjectedValue:
    if isinstance(value, CanonicalValue):
        return project_canonical_value(value.root)
    if value is None:
        return ProjectedNull()
    if isinstance(value, (str, bool, int, float)):
        return ProjectedScalar(value)
    if isinstance(value, list):
        return ProjectedCollection(tuple(project_canonical_value(item) for item in value))
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ContextProjectionError(
                "context.projection.canonical_value_invalid",
                "canonical object contains a non-string key",
            )
        return _object(
            [ProjectedField(key, project_canonical_value(item)) for key, item in value.items()]
        )
    raise ContextProjectionError(
        "context.projection.canonical_value_invalid",
        f"unsupported canonical value {type(value).__name__}",
    )


@dataclass(slots=True)
class SemanticProjectionBase:
    session: ProjectionSession
    names: NameProjector
    behavior: BehaviorProjectionPort | None = None
    planning: PlanningProjectionPort | None = None

    def _base_fields(
        self,
        identity: SubjectIdentity,
        source: PropertyDefinitionBase | Schema,
        children: tuple[RequestedField, ...],
        *,
        property_lifecycle: bool,
    ) -> tuple[list[ProjectedField], set[str]]:
        fields: list[ProjectedField] = []
        handled: set[str] = set()
        for child in children:
            if child.name == "id":
                fields.append(ProjectedField("id", ProjectedScalar(identity.stable_id)))
            elif child.name == "name":
                fields.append(
                    ProjectedField(
                        "name",
                        self.names.project(
                            identity.local_name,
                            child,
                            owner=source.group.ref
                            if property_lifecycle and isinstance(source, PropertyDefinitionBase)
                            else None,
                        ),
                    )
                )
            elif child.name == "description":
                fields.append(ProjectedField("description", _optional_scalar(source.description)))
            elif child.name == "tags":
                if not isinstance(source, SemanticMetadata):
                    raise ContextProjectionError(
                        "context.projection.runtime_gap",
                        "current Runtime IR does not represent tags for this subject",
                    )
                fields.append(ProjectedField("tags", _strings(source.tags or [])))
            elif child.name == "roles":
                fields.append(
                    ProjectedField("roles", _strings(getattr(source, "roles", None) or []))
                )
            elif child.name == "notes":
                if not isinstance(source, SemanticMetadata):
                    raise ContextProjectionError(
                        "context.projection.runtime_gap",
                        "current Runtime IR does not represent notes for this subject",
                    )
                items = []
                for explanation in source.notes or []:
                    item_fields: list[ProjectedField] = []
                    for requested in child.children:
                        if requested.name == "kind":
                            item_fields.append(
                                ProjectedField("kind", ProjectedScalar(explanation.kind))
                            )
                        elif requested.name == "text":
                            item_fields.append(
                                ProjectedField("text", ProjectedScalar(explanation.text))
                            )
                    items.append(_object(item_fields))
                fields.append(ProjectedField("notes", ProjectedCollection(tuple(items))))
            elif child.name == "group":
                group_ref = self.session.semantic.ownership.group_for(identity)
                fields.append(
                    ProjectedField(
                        "group",
                        ProjectedNull()
                        if group_ref is None
                        else project_semantic_link(
                            semantic_link_source(group_ref),
                            child,
                            self.names,
                        ),
                    )
                )
            elif child.name == "feature":
                feature_ref = self.session.semantic.ownership.feature_for(identity)
                fields.append(
                    ProjectedField(
                        "feature",
                        ProjectedNull()
                        if feature_ref is None
                        else project_semantic_link(
                            semantic_link_source(feature_ref),
                            child,
                            self.names,
                        ),
                    )
                )
            elif child.name == "lifecycle" and property_lifecycle:
                if not isinstance(source, PropertyDefinitionBase):
                    raise RuntimeError("property lifecycle requested from non-property")
                fields.append(ProjectedField("lifecycle", self._project_lifecycle(source, child)))
            else:
                continue
            handled.add(child.name)
        return fields, handled

    def _project_lifecycle(
        self,
        source: PropertyDefinitionBase,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        deprecated = source.deprecated
        for child in requested_children(request, ContextTypeRef("lifecycle")):
            if child.name == "deprecated":
                fields.append(ProjectedField("deprecated", ProjectedScalar(deprecated is not None)))
            elif child.name == "since":
                fields.append(
                    ProjectedField(
                        "since",
                        _optional_scalar(deprecated.since if deprecated is not None else None),
                    )
                )
            elif child.name == "reason":
                fields.append(
                    ProjectedField(
                        "reason",
                        _optional_scalar(deprecated.reason if deprecated is not None else None),
                    )
                )
            elif child.name == "replaced_by":
                replacement = (
                    deprecated.replaced_by.ref
                    if deprecated is not None and deprecated.replaced_by is not None
                    else None
                )
                fields.append(
                    ProjectedField(
                        "replaced_by",
                        ProjectedNull()
                        if replacement is None
                        else project_semantic_link(
                            semantic_link_source(replacement),
                            child,
                            self.names,
                        ),
                    )
                )
            elif child.name == "removed":
                fields.append(ProjectedField("removed", ProjectedScalar(source.removed)))
        return _object(fields)

    def _project_length(
        self,
        exact: int | None,
        minimum: int | None,
        maximum: int | None,
        request: RequestedField,
    ) -> ProjectedObject:
        values = {"exact": exact, "min": minimum, "max": maximum}
        return _object(
            [
                ProjectedField(
                    child.name,
                    ProjectedScalar(values[child.name.removeprefix("has_")] is not None)
                    if child.name.startswith("has_")
                    else _optional_scalar(values[child.name]),
                )
                for child in requested_children(request, ContextTypeRef("length"))
            ]
        )

    def _project_range(
        self,
        minimum: int | float | None,
        maximum: int | float | None,
        request: RequestedField,
    ) -> ProjectedObject:
        values = {"min": minimum, "max": maximum}
        return _object(
            [
                ProjectedField(
                    child.name,
                    ProjectedScalar(values[child.name.removeprefix("has_")] is not None)
                    if child.name.startswith("has_")
                    else _optional_scalar(values[child.name]),
                )
                for child in requested_children(request, ContextTypeRef("range"))
            ]
        )

    def _project_pattern(
        self,
        source: PatternConstraint,
        request: RequestedField,
    ) -> ProjectedObject:
        values = {
            "match": source.match or [],
            "starts": source.starts or [],
            "ends": source.ends or [],
            "allow": source.allow or [],
            "deny": source.deny or [],
        }
        return _object(
            [
                ProjectedField(
                    child.name,
                    _strings([json_text(item) for item in values[child.name.removesuffix("_json")]])
                    if child.name.endswith("_json")
                    else _strings(values[child.name]),
                )
                for child in requested_children(request, ContextTypeRef("pattern"))
            ]
        )

    def _resolve_property(
        self,
        ref: str,
    ) -> tuple[SubjectIdentity, PropertyDefinition, PropertyValueKind]:
        properties = self.session.ir.properties
        subject: SelectionSubject
        kind: PropertyValueKind
        if ref.startswith("#/properties/primitives/"):
            subject = "property.primitive"
            kind = "primitive"
            source: PropertyDefinition | None = properties.primitives.get(
                ref.removeprefix("#/properties/primitives/")
            )
        elif ref.startswith("#/properties/enums/"):
            subject = "property.enum"
            kind = "enum"
            source = properties.enums.get(ref.removeprefix("#/properties/enums/"))
        elif ref.startswith("#/properties/composites/"):
            subject = "property.composite"
            kind = "composite"
            source = properties.composites.get(ref.removeprefix("#/properties/composites/"))
        elif ref.startswith("#/properties/literals/"):
            subject = "property.literal"
            kind = "literal"
            source = properties.literals.get(ref.removeprefix("#/properties/literals/"))
        elif ref.startswith("#/properties/unions/"):
            subject = "property.union"
            kind = "union"
            source = properties.unions.get(ref.removeprefix("#/properties/unions/"))
        elif ref.startswith("#/properties/records/"):
            subject = "property.record"
            kind = "record"
            source = properties.records.get(ref.removeprefix("#/properties/records/"))
        elif ref.startswith("#/properties/tuples/"):
            subject = "property.tuple"
            kind = "tuple"
            source = properties.tuples.get(ref.removeprefix("#/properties/tuples/"))
        elif ref.startswith("#/properties/generics/"):
            subject = "property.generic"
            kind = "generic"
            source = properties.generics.get(ref.removeprefix("#/properties/generics/"))
        elif ref.startswith("#/properties/temporal/"):
            subject = "property.temporal"
            kind = "temporal"
            source = properties.temporal.get(ref.removeprefix("#/properties/temporal/"))
        else:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"{ref!r} is not a property reference",
            )

        if source is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"property reference {ref!r} does not resolve",
            )
        return SubjectIdentity(subject=subject, ref=ref), source, kind

    def _resolve_schema(self, ref: str) -> Schema:
        key = ref.removeprefix("#/schemas/")
        if key == ref or not key:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"{ref!r} is not a schema reference",
            )
        schema = self.session.ir.schemas.get(key)
        if schema is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"schema reference {ref!r} does not resolve",
            )
        return schema

    def _require_planning(self) -> PlanningProjectionPort:
        if self.planning is None:
            raise RuntimeError("semantic projector planning delegation is not configured")
        return self.planning

    def _require_behavior(self) -> BehaviorProjectionPort:
        if self.behavior is None:
            raise RuntimeError("semantic projector behavior delegation is not configured")
        return self.behavior

    def _resolve_expression(self, source: ExpressionRef) -> Expression:
        key = source.ref.removeprefix("#/expressions/")
        expression = self.session.ir.expressions.get(key)
        if expression is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"expression reference {source.ref!r} does not resolve",
            )
        return expression

    def _unsupported(self, context: str, field: str) -> None:
        raise ContextProjectionError(
            "context.projection.unsupported",
            f"{context} field {field!r} is not implemented",
        )

    def _project_array_bounds(
        self,
        source: FieldArray,
        request: RequestedField,
    ) -> ProjectedObject:
        values = {"min": source.min, "max": source.max}
        return _object(
            [
                ProjectedField(
                    child.name,
                    ProjectedScalar(values[child.name.removeprefix("has_")] is not None)
                    if child.name.startswith("has_")
                    else _optional_scalar(values[child.name]),
                )
                for child in requested_children(request, ContextTypeRef("array-bounds"))
            ]
        )

    def project_schema(
        self,
        identity: SubjectIdentity,
        source: Schema,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        raise NotImplementedError

    def project_field_value(
        self,
        source: FieldReference,
        request: RequestedField,
    ) -> ProjectedObject:
        raise NotImplementedError


def project_semantic_metadata(
    name: str, source: SemanticMetadata, request: RequestedField
) -> ProjectedField:
    """Project universal ``tags`` or ``notes`` metadata (decision 0012)."""

    if name == "tags":
        return ProjectedField("tags", _strings(source.tags or []))
    if name == "roles":
        return ProjectedField("roles", _strings(getattr(source, "roles", None) or []))
    items = []
    for explanation in source.notes or []:
        item_fields: list[ProjectedField] = []
        for requested in request.children:
            if requested.name == "kind":
                item_fields.append(ProjectedField("kind", ProjectedScalar(explanation.kind)))
            elif requested.name == "text":
                item_fields.append(ProjectedField("text", ProjectedScalar(explanation.text)))
        items.append(_object(item_fields))
    return ProjectedField("notes", ProjectedCollection(tuple(items)))
