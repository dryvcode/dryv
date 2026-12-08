from __future__ import annotations

from dryv.engine.contracts.semantic.definitions.constraints import TemporalDuration
from dryv.engine.contracts.semantic.definitions.types import (
    ArrayTypeExpression,
    GenericApplicationExpression,
    LiteralTypeExpression,
    NullableTypeExpression,
    ObjectTypeExpression,
    PrimitiveTypeExpression,
    RecordTypeExpression,
    ReferenceTypeExpression,
    TupleTypeExpression,
    TypeExpression,
    TypeParameterExpression,
    UnionTypeExpression,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children
from .semantic_base import (
    SemanticProjectionBase,
    _object,
    _optional_scalar,
    project_canonical_value,
)
from .session_error import ContextProjectionError

_TYPE_VARIANT_FIELDS = frozenset(
    {
        "arguments",
        "fields",
        "items",
        "keys",
        "length",
        "members",
        "name",
        "target",
        "value",
        "values",
    }
)


class SemanticTypeProjector(SemanticProjectionBase):
    def project_duration(
        self,
        source: TemporalDuration,
        request: RequestedField,
    ) -> ProjectedObject:
        values = {
            "years": source.years,
            "months": source.months,
            "days": source.days,
            "hours": source.hours,
            "minutes": source.minutes,
            "seconds": source.seconds,
            "milliseconds": source.milliseconds,
        }
        return _object(
            [
                ProjectedField(child.name, _optional_scalar(values[child.name]))
                for child in requested_children(request, ContextTypeRef("duration"))
            ]
        )

    def project_type(
        self,
        source: TypeExpression,
        request: RequestedField,
    ) -> ProjectedObject:
        node = source.root
        type_key = {
            PrimitiveTypeExpression: "primitive-type",
            ReferenceTypeExpression: "reference-type",
            LiteralTypeExpression: "literal-type",
            ArrayTypeExpression: "array-type",
            TupleTypeExpression: "tuple-type",
            RecordTypeExpression: "record-type",
            ObjectTypeExpression: "object-type",
            UnionTypeExpression: "union-type",
            TypeParameterExpression: "parameter-type",
            GenericApplicationExpression: "generic-type",
            NullableTypeExpression: "nullable-type",
        }.get(type(node))
        if type_key is None:
            raise ContextProjectionError(
                "context.projection.type_unsupported",
                f"unsupported TypeExpression node {type(node).__name__}",
            )
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef(type_key)):
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(node.kind)))
            elif isinstance(node, PrimitiveTypeExpression) and child.name == "name":
                fields.append(ProjectedField("name", ProjectedScalar(node.name)))
            elif isinstance(node, ReferenceTypeExpression) and child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        project_semantic_link(semantic_link_source(node.ref), child, self.names),
                    )
                )
            elif isinstance(node, LiteralTypeExpression) and child.name == "value":
                fields.append(ProjectedField("value", project_canonical_value(node.value)))
            elif isinstance(node, ArrayTypeExpression) and child.name == "items":
                fields.append(ProjectedField("items", self.project_type(node.items, child)))
            elif isinstance(node, ArrayTypeExpression) and child.name == "length":
                fields.append(
                    ProjectedField(
                        "length",
                        ProjectedNull()
                        if node.length is None
                        else self._project_length(
                            node.length.exact, node.length.min, node.length.max, child
                        ),
                    )
                )
            elif isinstance(node, TupleTypeExpression) and child.name == "items":
                fields.append(
                    ProjectedField(
                        "items",
                        ProjectedCollection(
                            tuple(self.project_type(item, child) for item in node.items)
                        ),
                    )
                )
            elif isinstance(node, RecordTypeExpression) and child.name == "keys":
                fields.append(ProjectedField("keys", self.project_type(node.keys, child)))
            elif isinstance(node, RecordTypeExpression) and child.name == "values":
                fields.append(ProjectedField("values", self.project_type(node.values, child)))
            elif isinstance(node, ObjectTypeExpression) and child.name == "fields":
                items = []
                required = set(node.required)
                for name, value in sorted(node.fields.items()):
                    item_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("object-type-field")):
                        if requested.name == "name":
                            item_fields.append(
                                ProjectedField("name", self.names.project(name, requested))
                            )
                        elif requested.name == "type":
                            item_fields.append(
                                ProjectedField("type", self.project_type(value, requested))
                            )
                        elif requested.name == "required":
                            item_fields.append(
                                ProjectedField("required", ProjectedScalar(name in required))
                            )
                    items.append(_object(item_fields))
                fields.append(ProjectedField("fields", ProjectedCollection(tuple(items))))
            elif isinstance(node, UnionTypeExpression) and child.name == "members":
                fields.append(
                    ProjectedField(
                        "members",
                        ProjectedCollection(
                            tuple(self.project_type(item, child) for item in node.members)
                        ),
                    )
                )
            elif isinstance(node, TypeParameterExpression) and child.name == "name":
                fields.append(ProjectedField("name", self.names.project(node.name, child)))
            elif isinstance(node, GenericApplicationExpression) and child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        project_semantic_link(semantic_link_source(node.target), child, self.names),
                    )
                )
            elif isinstance(node, GenericApplicationExpression) and child.name == "arguments":
                fields.append(
                    ProjectedField(
                        "arguments",
                        ProjectedCollection(
                            tuple(self.project_type(item, child) for item in node.arguments)
                        ),
                    )
                )
            elif isinstance(node, NullableTypeExpression) and child.name == "value":
                fields.append(ProjectedField("value", self.project_type(node.value, child)))
            elif child.name in _TYPE_VARIANT_FIELDS:
                # A template can request fields for multiple discriminated branches.
                # Nonmatching branches remain absent from the projected object.
                continue
            else:
                self._unsupported(f"{type_key} TypeContext", child.name)
        return _object(fields)
