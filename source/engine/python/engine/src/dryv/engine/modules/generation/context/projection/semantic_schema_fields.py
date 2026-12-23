from __future__ import annotations

from dryv.engine.contracts.semantic.common import CanonicalValue
from dryv.engine.contracts.semantic.definitions.schemas import (
    FieldFind,
    FieldSource,
    FieldSourceBinding,
    Related,
    Relation,
    SchemaField,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef, SchemaFieldRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.semantic.invariant_forms import spatial_calculation
from dryv.engine.modules.semantic.validation.definitions.schema_storage import relation_key_pairs

from .classification import project_flags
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
    _object,
    _optional_scalar,
    _strings,
    json_text,
    project_canonical_value,
    project_semantic_metadata,
)
from .semantic_values import SemanticValueProjector


class SemanticSchemaFieldProjector(SemanticValueProjector):
    def _project_schema_field(
        self,
        name: str,
        source: SchemaField,
        request: RequestedField,
        *,
        owner: str,
        primary_key: bool | None,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-field")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
            elif child.name == "description":
                fields.append(ProjectedField("description", _optional_scalar(source.description)))
            elif child.name == "value":
                fields.append(ProjectedField("value", self.project_field_value(source, child)))
            elif child.name in {"tags", "roles", "notes"}:
                fields.append(project_semantic_metadata(child.name, source, child))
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
            elif child.name == "default":
                fields.append(
                    ProjectedField(
                        "default",
                        ProjectedNull()
                        if source.default is None
                        else self._project_default(source.default, child),
                    )
                )
            elif child.name == "mutation":
                fields.append(ProjectedField("mutation", _optional_scalar(source.mutation)))
            elif child.name == "find":
                fields.append(
                    ProjectedField(
                        "find",
                        ProjectedNull()
                        if source.find is None
                        else self._project_find(source.find, child),
                    )
                )
            elif child.name == "renamed_from":
                fields.append(
                    ProjectedField(
                        "renamed_from",
                        ProjectedNull()
                        if source.renamed_from is None
                        else self.names.project(source.renamed_from, child),
                    )
                )
            elif child.name == "copied_from":
                fields.append(
                    ProjectedField(
                        "copied_from",
                        ProjectedNull()
                        if source.copied_from is None
                        else self._project_schema_field_link(source.copied_from, child),
                    )
                )
            elif child.name == "sensitive":
                fields.append(
                    ProjectedField("sensitive", ProjectedScalar(source.sensitive is True))
                )
            elif child.name == "cursor":
                fields.append(ProjectedField("cursor", ProjectedScalar(source.cursor is True)))
            elif child.name == "filename":
                fields.append(ProjectedField("filename", ProjectedScalar(source.filename is True)))
            elif child.name == "mediatype":
                fields.append(
                    ProjectedField("mediatype", ProjectedScalar(source.mediatype is True))
                )
            elif child.name == "policy":
                fields.append(
                    ProjectedField(
                        "policy",
                        self._project_field_policy(source, child),
                    )
                )
            elif child.name == "relation":
                fields.append(
                    ProjectedField(
                        "relation",
                        ProjectedNull()
                        if source.relation is None
                        else self._project_relation(owner, name, source.relation, child),
                    )
                )
            elif child.name == "related":
                fields.append(
                    ProjectedField(
                        "related",
                        ProjectedNull()
                        if source.related is None
                        else self._project_related(source.related, child),
                    )
                )
            elif child.name == "sources":
                fields.append(
                    ProjectedField(
                        "sources",
                        ProjectedCollection(
                            tuple(
                                self._project_field_source(name, item, child)
                                for name, item in sorted((source.sources or {}).items())
                            )
                        ),
                    )
                )
            elif child.name == "generated":
                result = (
                    None
                    if source.generated is None
                    else spatial_calculation(self.session.ir, source.generated.expression)
                )
                if result is None:
                    fields.append(ProjectedField("generated", ProjectedNull()))
                else:
                    items: list[ProjectedField] = []
                    for part in requested_children(child, ContextTypeRef("generated-column")):
                        if part.name == "field":
                            items.append(
                                ProjectedField("field", self.names.project(result.field, part))
                            )
                        elif part.name == "function":
                            items.append(
                                ProjectedField("function", ProjectedScalar(result.function))
                            )
                        elif part.name == "stored":
                            items.append(ProjectedField("stored", ProjectedScalar(True)))
                    fields.append(ProjectedField("generated", _object(items)))
            elif child.name == "storage":
                fields.append(
                    ProjectedField(
                        "storage",
                        ProjectedNull()
                        if primary_key is None
                        else self._project_field_storage(primary_key, child),
                    )
                )
            else:
                self._unsupported("SchemaFieldContext", child.name)
        return _object(fields)

    def _project_field_storage(self, primary_key: bool, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-field-storage")):
            if child.name == "primary_key":
                fields.append(ProjectedField("primary_key", ProjectedScalar(primary_key)))
            else:
                self._unsupported("SchemaFieldStorageContext", child.name)
        return _object(fields)

    def _project_field_policy(
        self,
        source: SchemaField,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        behavior = self._require_behavior()
        policy = source.policy
        for child in requested_children(request, ContextTypeRef("field-policy")):
            reference = None
            if policy is not None:
                if child.name == "read":
                    reference = policy.read
                elif child.name == "write":
                    reference = policy.write
            fields.append(
                ProjectedField(
                    child.name,
                    ProjectedNull()
                    if reference is None
                    else behavior.project_policy_ref(reference, child),
                )
            )
        return _object(fields)

    def _project_schema_field_link(
        self,
        source: SchemaFieldRef,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-field-link")):
            if child.name == "schema":
                fields.append(
                    ProjectedField(
                        "schema",
                        project_semantic_link(
                            semantic_link_source(source.ref),
                            child,
                            self.names,
                        ),
                    )
                )
            elif child.name == "field":
                fields.append(
                    ProjectedField(
                        "field",
                        self.names.project(source.field, child),
                    )
                )
            elif child.name == "generated":
                fields.append(
                    ProjectedField(
                        "generated", self._require_planning().project_generated(source.ref, child)
                    )
                )
        return _object(fields)

    def _project_relation(
        self,
        owner: str,
        name: str,
        source: Relation,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        pairs = relation_key_pairs(self.session.ir, owner, name)
        for child in requested_children(request, ContextTypeRef("relation")):
            if child.name in {"source_fields", "target_fields"}:
                index = 0 if child.name == "source_fields" else 1
                values = tuple(self.names.project(pair[index], child) for pair in pairs)
                fields.append(ProjectedField(child.name, ProjectedCollection(values)))
            elif child.name == "description":
                fields.append(ProjectedField("description", _optional_scalar(source.description)))
            elif child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "relation-classification",
                            frozenset({source.cardinality.replace("-", "_")}),
                        ),
                    )
                )
            elif child.name in {"on_delete_is", "on_update_is"}:
                lifecycle = source.on_delete if child.name == "on_delete_is" else source.on_update
                fields.append(
                    ProjectedField(
                        child.name,
                        project_flags(
                            child,
                            "relation-lifecycle-classification",
                            frozenset() if lifecycle is None else frozenset({lifecycle}),
                        ),
                    )
                )
            elif child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        self._project_schema_field_link(source.target, child),
                    )
                )
            elif child.name == "enforcement":
                fields.append(ProjectedField("enforcement", ProjectedScalar(source.enforcement)))
            elif child.name == "cardinality":
                fields.append(ProjectedField("cardinality", ProjectedScalar(source.cardinality)))
            elif child.name == "on_delete":
                fields.append(ProjectedField("on_delete", _optional_scalar(source.on_delete)))
            elif child.name == "on_update":
                fields.append(ProjectedField("on_update", _optional_scalar(source.on_update)))
        return _object(fields)

    def _project_related(
        self,
        source: Related,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("related")):
            if child.name == "via":
                fields.append(
                    ProjectedField(
                        "via",
                        self._project_schema_field_link(source.via, child),
                    )
                )
            elif child.name == "inverse":
                fields.append(
                    ProjectedField(
                        "inverse",
                        ProjectedNull()
                        if source.inverse is None
                        else self._project_schema_field_link(source.inverse, child),
                    )
                )
            elif child.name == "cardinality":
                fields.append(
                    ProjectedField(
                        "cardinality",
                        _optional_scalar(source.cardinality),
                    )
                )
        return _object(fields)

    def _project_field_source(
        self,
        name: str,
        source: FieldSource,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        behavior = self._require_behavior()
        for child in requested_children(request, ContextTypeRef("field-source")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
            elif child.name == "purpose":
                fields.append(ProjectedField("purpose", ProjectedScalar(source.purpose)))
            elif child.name == "output":
                fields.append(
                    ProjectedField(
                        "output",
                        behavior.project_operation_port_link(source.output, child),
                    )
                )
            elif child.name == "inputs":
                fields.append(
                    ProjectedField(
                        "inputs",
                        ProjectedCollection(
                            tuple(
                                self._project_field_source_binding(item, child)
                                for item in source.inputs or []
                            )
                        ),
                    )
                )
        return _object(fields)

    def _project_field_source_binding(
        self,
        source: FieldSourceBinding,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        behavior = self._require_behavior()
        for child in requested_children(
            request,
            ContextTypeRef("field-source-binding"),
        ):
            if child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        behavior.project_operation_port_link(source.target, child),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.source.kind)))
            elif child.name == "field":
                from dryv.engine.contracts.semantic.definitions.schemas import SourceFieldInput

                fields.append(
                    ProjectedField(
                        "field",
                        self._project_schema_field_link(
                            source.source.value,
                            child,
                        )
                        if isinstance(source.source, SourceFieldInput)
                        else ProjectedNull(),
                    )
                )
        return _object(fields)

    def _project_default(
        self,
        source: CanonicalValue | ExpressionRef,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("default-value")):
            if child.name == "kind":
                fields.append(
                    ProjectedField(
                        "kind",
                        ProjectedScalar(
                            "expression" if isinstance(source, ExpressionRef) else "value"
                        ),
                    )
                )
            elif child.name == "value":
                fields.append(
                    ProjectedField(
                        "value",
                        ProjectedNull()
                        if isinstance(source, ExpressionRef)
                        else project_canonical_value(source),
                    )
                )
            elif child.name == "value_json":
                fields.append(
                    ProjectedField(
                        "value_json",
                        ProjectedNull()
                        if isinstance(source, ExpressionRef)
                        else ProjectedScalar(json_text(source)),
                    )
                )
            elif child.name == "expression":
                fields.append(
                    ProjectedField(
                        "expression",
                        project_semantic_link(
                            semantic_link_source(source.ref),
                            child,
                            self.names,
                        )
                        if isinstance(source, ExpressionRef)
                        else ProjectedNull(),
                    )
                )
        return _object(fields)

    def _project_find(
        self,
        source: FieldFind,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("field-query")):
            if child.name == "filter":
                fields.append(ProjectedField("filter", _strings(source.filter or [])))
            elif child.name == "sort":
                fields.append(ProjectedField("sort", ProjectedScalar(source.sort is True)))
            elif child.name == "search":
                fields.append(ProjectedField("search", ProjectedScalar(source.search is True)))
            elif child.name == "allow_nested":
                fields.append(
                    ProjectedField("allow_nested", ProjectedScalar(source.allow_nested is True))
                )
            elif child.name == "select":
                fields.append(
                    ProjectedField("select", ProjectedScalar(source.select or "optional"))
                )
        return _object(fields)
