from __future__ import annotations

from dryv.engine.contracts.semantic.definitions.properties import (
    BooleanProperty,
    CompositeProperty,
    EnumProperty,
    FileProperty,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    JsonProperty,
    LiteralProperty,
    NumberProperty,
    RecordProperty,
    StringProperty,
    TemporalProperty,
    TupleProperty,
    UnionProperty,
)
from dryv.engine.contracts.semantic.definitions.schemas import FieldArray, FieldReference
from dryv.engine.contracts.semantic.foundation.refs import SchemaRef, ValueRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .classification import project_flags
from .models import ProjectedField, ProjectedNull, ProjectedObject, ProjectedScalar
from .requests import RequestedField, requested_children
from .semantic_base import _object
from .semantic_structural_properties import SemanticStructuralPropertyProjector
from .state import ProjectionCacheKey


class SemanticValueProjector(SemanticStructuralPropertyProjector):
    def project_array_bounds(
        self,
        source: FieldArray,
        request: RequestedField,
    ) -> ProjectedObject:
        return self._project_array_bounds(source, request)

    def _semantic_value_flags(
        self,
        kind: str,
        ref: str | None,
        request: RequestedField,
    ) -> frozenset[str]:
        active = {kind}
        requested = {
            child.name
            for child in requested_children(
                request, ContextTypeRef("semantic-value-classification")
            )
        }
        if (
            kind != "property"
            or ref is None
            or requested
            <= {
                "property",
                "schema",
                "unknown",
                "dynamic",
                "geometry",
            }
        ):
            return frozenset(active)
        _identity, source, property_kind = self._resolve_property(ref)
        active.add(property_kind)
        if isinstance(
            source, (StringProperty, NumberProperty, BooleanProperty, FileProperty, JsonProperty)
        ):
            active.update(self._primitive_flags(source))
        elif isinstance(source, TemporalProperty):
            active.add(source.kind.replace("-", "_"))
        return frozenset(active)

    def project_field_value(
        self,
        source: FieldReference,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        children = requested_children(request, ContextTypeRef("semantic-value"))
        for child in children:
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "semantic-value-classification",
                            self._semantic_value_flags(source.kind, source.ref, child),
                        ),
                    )
                )
            elif child.name == "generated":
                fields.append(
                    ProjectedField(
                        "generated", self._require_planning().project_generated(source.ref, child)
                    )
                )
            elif child.name == "geometry":
                geometry = source.geometry
                if geometry is None:
                    fields.append(ProjectedField("geometry", ProjectedNull()))
                else:
                    components: dict[str, str | int | bool] = {
                        "shape": geometry.shape,
                        "srid": geometry.srid,
                        "dimensions": geometry.dimensions or "xy",
                        "geography": geometry.geography is True,
                    }
                    fields.append(
                        ProjectedField(
                            "geometry",
                            _object(
                                [
                                    ProjectedField(
                                        requested.name, ProjectedScalar(components[requested.name])
                                    )
                                    for requested in requested_children(
                                        child, ContextTypeRef("geometry")
                                    )
                                ]
                            ),
                        )
                    )
            elif child.name == "property":
                if source.kind != "property" or source.ref is None:
                    fields.append(ProjectedField("property", ProjectedNull()))
                else:
                    fields.append(
                        ProjectedField(
                            "property",
                            self._project_property_value(source.ref, child),
                        )
                    )
            elif child.name == "schema":
                if source.kind != "schema" or source.ref is None:
                    fields.append(ProjectedField("schema", ProjectedNull()))
                else:
                    schema = self._resolve_schema(source.ref)
                    identity = SubjectIdentity(subject="schema", ref=source.ref)
                    fields.append(
                        ProjectedField(
                            "schema",
                            self.project_schema(identity, schema, child),
                        )
                    )
        return _object(fields)

    def project_value_ref(
        self,
        source: ValueRef,
        request: RequestedField,
    ) -> ProjectedObject:
        kind = "schema" if isinstance(source, SchemaRef) else "property"
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("semantic-value")):
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(kind)))
            elif child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "semantic-value-classification",
                            self._semantic_value_flags(kind, source.ref, child),
                        ),
                    )
                )
            elif child.name == "schema":
                if kind != "schema":
                    fields.append(ProjectedField("schema", ProjectedNull()))
                else:
                    schema = self._resolve_schema(source.ref)
                    identity = SubjectIdentity(subject="schema", ref=source.ref)
                    fields.append(
                        ProjectedField("schema", self.project_schema(identity, schema, child))
                    )
            elif child.name == "generated":
                fields.append(
                    ProjectedField(
                        "generated", self._require_planning().project_generated(source.ref, child)
                    )
                )
            elif child.name == "geometry":
                fields.append(ProjectedField("geometry", ProjectedNull()))
            elif child.name == "property":
                if kind != "property":
                    fields.append(ProjectedField("property", ProjectedNull()))
                else:
                    fields.append(
                        ProjectedField("property", self._project_property_value(source.ref, child))
                    )
        return _object(fields)

    def _project_property_value(
        self,
        ref: str,
        request: RequestedField,
    ) -> ProjectedObject:
        key = ProjectionCacheKey("property-semantic-value", ref, request)
        return self.session.state.resolve(
            key,
            lambda: self._project_property_value_uncached(ref, request),
        )

    def _project_property_value_uncached(
        self,
        ref: str,
        request: RequestedField,
    ) -> ProjectedObject:
        identity, source, kind = self._resolve_property(ref)
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("property-semantic-value")):
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(kind)))
                continue
            if child.name != kind:
                fields.append(ProjectedField(child.name, ProjectedNull()))
                continue
            if kind == "primitive" and isinstance(
                source,
                (StringProperty, NumberProperty, BooleanProperty, FileProperty, JsonProperty),
            ):
                value = self.project_primitive(identity, source, child)
            elif kind == "enum" and isinstance(source, EnumProperty):
                value = self.project_enum(identity, source, child)
            elif kind == "composite" and isinstance(source, CompositeProperty):
                value = self.project_composite(identity, source, child)
            elif kind == "literal" and isinstance(source, LiteralProperty):
                value = self.project_literal(identity, source, child)
            elif kind == "union" and isinstance(source, UnionProperty):
                value = self.project_union(identity, source, child)
            elif kind == "record" and isinstance(source, RecordProperty):
                value = self.project_record(identity, source, child)
            elif kind == "tuple" and isinstance(source, TupleProperty):
                value = self.project_tuple(identity, source, child)
            elif kind == "generic" and isinstance(
                source, (GenericDefinitionProperty, GenericApplicationProperty)
            ):
                value = self.project_generic(identity, source, child)
            elif kind == "temporal" and isinstance(source, TemporalProperty):
                value = self.project_temporal(identity, source, child)
            else:
                raise RuntimeError("resolved property kind and source type diverged")
            fields.append(ProjectedField(child.name, value))
        return _object(fields)
