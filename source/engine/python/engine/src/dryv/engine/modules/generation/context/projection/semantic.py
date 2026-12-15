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
from dryv.engine.contracts.semantic.definitions.schemas import Schema
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .models import ProjectedObject
from .requests import RequestedField, RequestedRoot
from .semantic_base import project_canonical_value
from .semantic_schema import SemanticSchemaProjector
from .session_error import ContextProjectionError


class SemanticProjector(SemanticSchemaProjector):
    def project_subject(
        self,
        identity: SubjectIdentity,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        indexed = self.session.semantic.selection.resolve(identity)
        item = indexed.item
        subject = identity.subject
        if subject == "schema" and isinstance(item, Schema):
            return self.project_schema(identity, item, request)
        if subject == "property.primitive" and isinstance(
            item, (StringProperty, NumberProperty, BooleanProperty, FileProperty, JsonProperty)
        ):
            return self.project_primitive(identity, item, request)
        if subject == "property.enum" and isinstance(item, EnumProperty):
            return self.project_enum(identity, item, request)
        if subject == "property.composite" and isinstance(item, CompositeProperty):
            return self.project_composite(identity, item, request)
        if subject == "property.literal" and isinstance(item, LiteralProperty):
            return self.project_literal(identity, item, request)
        if subject == "property.union" and isinstance(item, UnionProperty):
            return self.project_union(identity, item, request)
        if subject == "property.record" and isinstance(item, RecordProperty):
            return self.project_record(identity, item, request)
        if subject == "property.tuple" and isinstance(item, TupleProperty):
            return self.project_tuple(identity, item, request)
        if subject == "property.generic" and isinstance(
            item, (GenericDefinitionProperty, GenericApplicationProperty)
        ):
            return self.project_generic(identity, item, request)
        if subject == "property.temporal" and isinstance(item, TemporalProperty):
            return self.project_temporal(identity, item, request)
        raise ContextProjectionError(
            "context.projection.subject_unsupported",
            f"subject {identity.subject!r} is not implemented by the semantic projector",
        )


__all__ = ["SemanticProjector", "project_canonical_value"]
