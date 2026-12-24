from __future__ import annotations

from dryv.engine.contracts.semantic.definitions.properties import (
    CompositeProperty,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    RecordProperty,
    TupleProperty,
    UnionProperty,
)
from dryv.engine.contracts.semantic.definitions.schemas import CompositeField
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .semantic_base import _object, _optional_scalar, _strings, project_canonical_value
from .semantic_scalar_properties import SemanticScalarPropertyProjector


class SemanticStructuralPropertyProjector(SemanticScalarPropertyProjector):
    def project_composite(
        self,
        identity: SubjectIdentity,
        source: CompositeProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("composite-property"))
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
            elif child.name == "fields":
                projected = tuple(
                    self._project_composite_field(name, value, child)
                    for name, value in sorted(source.fields.items())
                )
                fields.append(ProjectedField("fields", ProjectedCollection(projected)))
            elif child.name == "invariants":
                behavior = self._require_behavior()
                fields.append(
                    ProjectedField(
                        "invariants",
                        ProjectedCollection(
                            tuple(
                                behavior.project_expression_value(
                                    SubjectIdentity(
                                        subject="expression",
                                        ref=invariant.ref,
                                    ),
                                    self._resolve_expression(invariant),
                                    child,
                                )
                                for invariant in source.invariants
                            )
                        ),
                    )
                )
            else:
                self._unsupported("CompositePropertyContext", child.name)
        return _object(fields)

    def _project_composite_field(
        self,
        name: str,
        source: CompositeField,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("composite-field")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
            elif child.name == "value":
                fields.append(ProjectedField("value", self.project_field_value(source, child)))
            elif child.name == "optional":
                fields.append(ProjectedField("optional", ProjectedScalar(source.optional is True)))
            elif child.name == "nullable":
                fields.append(ProjectedField("nullable", ProjectedScalar(source.nullable is True)))
            elif child.name == "array":
                fields.append(
                    ProjectedField(
                        "array",
                        ProjectedNull()
                        if source.array is None
                        else self._project_array_bounds(source.array, child),
                    )
                )
            elif child.name == "tags":
                fields.append(ProjectedField("tags", _strings(source.tags or [])))
            else:
                self._unsupported("CompositeFieldContext", child.name)
        return _object(fields)

    def project_union(
        self,
        identity: SubjectIdentity,
        source: UnionProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("union-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "discriminant":
                fields.append(
                    ProjectedField("discriminant", self.names.project(source.discriminant, child))
                )
            elif child.name == "representation":
                fields.append(
                    ProjectedField(
                        "representation", ProjectedScalar(source.representation or "adjacent")
                    )
                )
            elif child.name == "members":
                projected = []
                for name, member in sorted(source.members.items()):
                    item_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("union-member")):
                        if requested.name == "name":
                            item_fields.append(
                                ProjectedField("name", self._member_name(name, requested))
                            )
                        elif requested.name == "type":
                            item_fields.append(
                                ProjectedField("type", self.project_type(member, requested))
                            )
                    projected.append(_object(item_fields))
                fields.append(ProjectedField("members", ProjectedCollection(tuple(projected))))
            else:
                self._unsupported("UnionPropertyContext", child.name)
        return _object(fields)

    def _member_name(self, key: str, request: RequestedField) -> ProjectedObject:
        """A member key is the tag on the wire, so `raw` keeps it whole, dots included."""
        name = self.names.project(key, request)
        return ProjectedObject(
            tuple(
                ProjectedField("raw", ProjectedScalar(key)) if item.name == "raw" else item
                for item in name.fields
            )
        )

    def project_record(
        self,
        identity: SubjectIdentity,
        source: RecordProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("record-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "keys":
                fields.append(ProjectedField("keys", self.project_type(source.keys, child)))
            elif child.name == "values":
                fields.append(ProjectedField("values", self.project_type(source.values, child)))
            else:
                self._unsupported("RecordPropertyContext", child.name)
        return _object(fields)

    def project_tuple(
        self,
        identity: SubjectIdentity,
        source: TupleProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("tuple-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "items":
                projected = []
                for index, item in enumerate(source.items):
                    item_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("tuple-item")):
                        if requested.name == "index":
                            item_fields.append(ProjectedField("index", ProjectedScalar(index)))
                        elif requested.name == "type":
                            item_fields.append(
                                ProjectedField("type", self.project_type(item, requested))
                            )
                    projected.append(_object(item_fields))
                fields.append(ProjectedField("items", ProjectedCollection(tuple(projected))))
            else:
                self._unsupported("TuplePropertyContext", child.name)
        return _object(fields)

    def project_generic(
        self,
        identity: SubjectIdentity,
        source: GenericDefinitionProperty | GenericApplicationProperty,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("generic-property"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=True)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "parameters":
                parameters = (
                    source.parameters if isinstance(source, GenericDefinitionProperty) else []
                )
                projected = []
                for parameter in parameters:
                    item_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("generic-parameter")):
                        if requested.name == "name":
                            item_fields.append(
                                ProjectedField(
                                    "name", self.names.project(parameter.name, requested)
                                )
                            )
                        elif requested.name == "description":
                            item_fields.append(
                                ProjectedField(
                                    "description", _optional_scalar(parameter.description)
                                )
                            )
                    projected.append(_object(item_fields))
                fields.append(ProjectedField("parameters", ProjectedCollection(tuple(projected))))
            elif child.name == "value":
                value = source.value if isinstance(source, GenericDefinitionProperty) else None
                fields.append(
                    ProjectedField(
                        "value",
                        ProjectedNull() if value is None else self.project_type(value, child),
                    )
                )
            elif child.name == "target":
                target = source.target if isinstance(source, GenericApplicationProperty) else None
                fields.append(
                    ProjectedField(
                        "target",
                        ProjectedNull()
                        if target is None
                        else project_semantic_link(semantic_link_source(target), child, self.names),
                    )
                )
            elif child.name == "arguments":
                arguments = (
                    source.arguments if isinstance(source, GenericApplicationProperty) else []
                )
                fields.append(
                    ProjectedField(
                        "arguments",
                        ProjectedCollection(
                            tuple(self.project_type(item, child) for item in arguments)
                        ),
                    )
                )
            else:
                self._unsupported("GenericPropertyContext", child.name)
        return _object(fields)
