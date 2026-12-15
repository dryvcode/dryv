from __future__ import annotations

from dryv.engine.contracts.semantic.definitions.properties import (
    BooleanProperty,
    EnumProperty,
    FileProperty,
    JsonProperty,
    LiteralProperty,
    NumberProperty,
    StringProperty,
    TemporalProperty,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .classification import project_flags
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .semantic_base import _object, _optional_scalar, json_text, project_canonical_value
from .semantic_types import SemanticTypeProjector


class SemanticScalarPropertyProjector(SemanticTypeProjector):
    @staticmethod
    def _primitive_flags(
        source: StringProperty | NumberProperty | BooleanProperty | FileProperty | JsonProperty,
    ) -> frozenset[str]:
        active: set[str] = {source.type}
        if isinstance(source, (BooleanProperty, FileProperty, JsonProperty)):
            return frozenset(active)
        if source.kind is not None:
            active.add(source.kind.replace("-", "_"))
        if source.format is not None:
            active.add(source.format.replace("-", "_"))
        return frozenset(active)

    def project_primitive(
        self,
        identity: SubjectIdentity,
        source: StringProperty | NumberProperty | BooleanProperty | FileProperty | JsonProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("primitive-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "primitive-classification",
                            self._primitive_flags(source),
                        ),
                    )
                )
            elif child.name == "examples":
                fields.append(
                    ProjectedField(
                        "examples",
                        ProjectedCollection(
                            tuple(project_canonical_value(item) for item in source.examples)
                        ),
                    )
                )
            elif child.name == "type":
                fields.append(ProjectedField("type", ProjectedScalar(source.type)))
            elif child.name == "media_types":
                media = source.media_types if isinstance(source, FileProperty) else []
                fields.append(
                    ProjectedField(
                        "media_types",
                        ProjectedCollection(tuple(ProjectedScalar(item) for item in media)),
                    )
                )
            elif child.name == "max_bytes":
                size = source.max_bytes if isinstance(source, FileProperty) else None
                fields.append(ProjectedField("max_bytes", _optional_scalar(size)))
            elif child.name == "document":
                target = source.document if isinstance(source, JsonProperty) else None
                fields.append(
                    ProjectedField(
                        "document",
                        ProjectedNull()
                        if target is None
                        else project_semantic_link(
                            semantic_link_source(target.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "kind":
                kind = (
                    None
                    if isinstance(source, (BooleanProperty, FileProperty, JsonProperty))
                    else source.kind
                )
                fields.append(ProjectedField("kind", _optional_scalar(kind)))
            elif child.name == "format":
                value = (
                    source.format if isinstance(source, (StringProperty, NumberProperty)) else None
                )
                fields.append(ProjectedField("format", _optional_scalar(value)))
            elif child.name == "money":
                if isinstance(source, NumberProperty) and source.format == "money":
                    money: list[ProjectedField] = []
                    for part in requested_children(child, ContextTypeRef("money")):
                        if part.name == "currency":
                            money.append(
                                ProjectedField("currency", _optional_scalar(source.currency))
                            )
                        elif part.name == "minor_units":
                            money.append(
                                ProjectedField(
                                    "minor_units", ProjectedScalar(source.minor_units is True)
                                )
                            )
                        else:
                            self._unsupported("MoneyContext", part.name)
                    fields.append(ProjectedField("money", _object(money)))
                else:
                    fields.append(ProjectedField("money", ProjectedNull()))
            elif child.name == "normalization":
                normalization = source.normalization if isinstance(source, StringProperty) else None
                fields.append(
                    ProjectedField(
                        "normalization",
                        ProjectedNull()
                        if normalization is None
                        else _object(
                            [
                                ProjectedField(part.name, ProjectedScalar(normalization.trim))
                                for part in requested_children(
                                    child, ContextTypeRef("string-normalization")
                                )
                            ]
                        ),
                    )
                )
            elif child.name == "constraints":
                fields.append(
                    ProjectedField(
                        "constraints", self._project_primitive_constraints(source, child)
                    )
                )
            else:
                self._unsupported("PrimitivePropertyContext", child.name)
        return _object(fields)

    def _project_primitive_constraints(
        self,
        source: StringProperty | NumberProperty | BooleanProperty | FileProperty | JsonProperty,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("primitive-constraints")):
            if child.name == "length":
                length_constraint = source.length if isinstance(source, StringProperty) else None
                fields.append(
                    ProjectedField(
                        "length",
                        ProjectedNull()
                        if length_constraint is None
                        else self._project_length(
                            length_constraint.exact,
                            length_constraint.min,
                            length_constraint.max,
                            child,
                        ),
                    )
                )
            elif child.name == "pattern":
                pattern_constraint = source.pattern if isinstance(source, StringProperty) else None
                fields.append(
                    ProjectedField(
                        "pattern",
                        ProjectedNull()
                        if pattern_constraint is None
                        else self._project_pattern(pattern_constraint, child),
                    )
                )
            elif child.name == "range":
                range_constraint = source.range if isinstance(source, NumberProperty) else None
                fields.append(
                    ProjectedField(
                        "range",
                        ProjectedNull()
                        if range_constraint is None
                        else self._project_range(
                            range_constraint.min,
                            range_constraint.max,
                            child,
                        ),
                    )
                )
            elif child.name == "multiple_of":
                multiple_of = source.multiple_of if isinstance(source, NumberProperty) else None
                fields.append(ProjectedField("multiple_of", _optional_scalar(multiple_of)))
            elif child.name == "bits":
                bits = source.bits if isinstance(source, NumberProperty) else None
                fields.append(ProjectedField("bits", _optional_scalar(bits)))
            elif child.name == "unsigned":
                unsigned = source.unsigned if isinstance(source, NumberProperty) else None
                fields.append(ProjectedField("unsigned", _optional_scalar(unsigned)))
            elif child.name == "precision":
                precision = source.precision if isinstance(source, NumberProperty) else None
                fields.append(ProjectedField("precision", _optional_scalar(precision)))
            elif child.name == "scale":
                scale = source.scale if isinstance(source, NumberProperty) else None
                fields.append(ProjectedField("scale", _optional_scalar(scale)))
            elif child.name.startswith("has_"):
                attribute = child.name.removeprefix("has_")
                value = getattr(source, attribute, None)
                fields.append(ProjectedField(child.name, ProjectedScalar(value is not None)))
        return _object(fields)

    def project_enum(
        self,
        identity: SubjectIdentity,
        source: EnumProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("enum-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "examples":
                fields.append(
                    ProjectedField(
                        "examples",
                        ProjectedCollection(
                            tuple(project_canonical_value(item) for item in source.examples)
                        ),
                    )
                )
            elif child.name == "ordered":
                fields.append(ProjectedField("ordered", ProjectedScalar(source.ordered)))
            elif child.name == "values":
                entries = list(source.values.items())
                if not source.ordered:
                    entries.sort(key=lambda item: item[0])
                projected = []
                for name, member in entries:
                    item_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("enum-value")):
                        if requested.name == "name":
                            item_fields.append(
                                ProjectedField("name", self.names.project(name, requested))
                            )
                        elif requested.name == "value":
                            item_fields.append(
                                ProjectedField("value", ProjectedScalar(member.value))
                            )
                        elif requested.name == "value_json":
                            item_fields.append(
                                ProjectedField(
                                    "value_json", ProjectedScalar(json_text(member.value))
                                )
                            )
                        elif requested.name == "title":
                            item_fields.append(
                                ProjectedField("title", _optional_scalar(member.title))
                            )
                        elif requested.name == "description":
                            item_fields.append(
                                ProjectedField("description", _optional_scalar(member.description))
                            )
                    projected.append(_object(item_fields))
                fields.append(ProjectedField("values", ProjectedCollection(tuple(projected))))
            else:
                self._unsupported("EnumPropertyContext", child.name)
        return _object(fields)

    def project_literal(
        self,
        identity: SubjectIdentity,
        source: LiteralProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("literal-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "value":
                literal = source.value
                kind = (
                    "null"
                    if literal is None
                    else "boolean"
                    if isinstance(literal, bool)
                    else "string"
                    if isinstance(literal, str)
                    else "number"
                )
                item_fields: list[ProjectedField] = []
                for requested in requested_children(child, ContextTypeRef("literal-value")):
                    if requested.name == "kind":
                        item_fields.append(ProjectedField("kind", ProjectedScalar(kind)))
                    elif requested.name == "value":
                        item_fields.append(
                            ProjectedField("value", project_canonical_value(literal))
                        )
                fields.append(ProjectedField("value", _object(item_fields)))
            else:
                self._unsupported("LiteralPropertyContext", child.name)
        return _object(fields)

    def project_temporal(
        self,
        identity: SubjectIdentity,
        source: TemporalProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("temporal-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "temporal-classification",
                            frozenset({source.kind.replace("-", "_")}),
                        ),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "precision":
                fields.append(ProjectedField("precision", _optional_scalar(source.precision)))
            elif child.name == "point":
                fields.append(
                    ProjectedField(
                        "point",
                        ProjectedNull()
                        if source.point is None
                        else project_semantic_link(
                            semantic_link_source(source.point.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "constraints":
                fields.append(
                    ProjectedField(
                        "constraints",
                        self._project_temporal_constraints(source, child),
                    )
                )
            else:
                self._unsupported("TemporalPropertyContext", child.name)
        return _object(fields)

    def _project_temporal_constraints(
        self,
        source: TemporalProperty,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("temporal-constraints")):
            if child.name == "range":
                if source.range is None:
                    fields.append(ProjectedField("range", ProjectedNull()))
                else:
                    range_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("temporal-range")):
                        bound = source.range.min if requested.name == "min" else source.range.max
                        if bound is None:
                            value: ProjectedValue = ProjectedNull()
                        elif isinstance(bound.root, str):
                            value = ProjectedScalar(bound.root)
                        else:
                            value = project_semantic_link(
                                semantic_link_source(bound.root.ref),
                                requested,
                                self.names,
                            )
                        range_fields.append(ProjectedField(requested.name, value))
                    fields.append(ProjectedField("range", _object(range_fields)))
            elif child.name in {"past", "future"}:
                rule = source.past if child.name == "past" else source.future
                if rule is None:
                    value = ProjectedNull()
                elif isinstance(rule, bool):
                    value = ProjectedScalar(rule)
                else:
                    value = self.project_duration(rule, child)
                fields.append(ProjectedField(child.name, value))
            elif child.name == "time_zone":
                fields.append(ProjectedField("time_zone", _optional_scalar(source.time_zone)))
        return _object(fields)
