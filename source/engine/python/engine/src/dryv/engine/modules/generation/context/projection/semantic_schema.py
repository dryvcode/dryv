from __future__ import annotations

from dryv.engine.contracts.generation.context.read_plan import (
    QueryResultContext,
    ReadPlanSelectionContext,
)
from dryv.engine.contracts.semantic.definitions.schema_owner import SchemaOwner
from dryv.engine.contracts.semantic.definitions.schema_storage import SchemaStorageLookup
from dryv.engine.contracts.semantic.definitions.schemas import (
    Schema,
    SchemaStorageConstraint,
    SchemaStorageIndex,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.persistence.planning import selections
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.invariant_forms import (
    invariant_form,
)
from dryv.engine.modules.semantic.query_paths import query_result_cardinality
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    effective_invariants,
    effective_owners,
    effective_storage_namespace,
    effective_storage_store,
    query_result_selection,
    reusable_projection,
    soft_delete_marker,
)
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_primary_key,
    effective_storage_constraints,
    effective_storage_indexes,
    effective_storage_lookups,
)

from . import schema_views
from .cross_artifact_cache import resolve_schema_projection
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .read_plan import mirror, project_context_value
from .requests import RequestedField, RequestedRoot, requested_children
from .schema_storage import project_schema_storage
from .semantic_base import _object, _optional_scalar, project_canonical_value
from .semantic_schema_examples import project_example_field
from .semantic_schema_invariants import SchemaInvariantProjector


class SemanticSchemaProjector(SchemaInvariantProjector):
    def project_schema(
        self,
        identity: SubjectIdentity,
        source: Schema,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        return resolve_schema_projection(
            self.session,
            identity.stable_id,
            request,
            lambda: self._project_schema(identity, source, request),
        )

    def _project_storage_views(
        self, schema_name: str, source: Schema, request: RequestedField
    ) -> ProjectedField:
        return schema_views._project_storage_views(self, schema_name, source, request)

    def _project_schema_owner(self, owner: SchemaOwner, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-owner")):
            if child.name == "field":
                fields.append(ProjectedField("field", ProjectedScalar(owner.field)))
            elif child.name == "policy":
                fields.append(
                    ProjectedField(
                        "policy",
                        ProjectedNull()
                        if owner.policy is None
                        else project_semantic_link(
                            semantic_link_source(owner.policy.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "slot":
                fields.append(ProjectedField("slot", _optional_scalar(owner.name)))
        return _object(fields)

    def _project_schema(
        self,
        identity: SubjectIdentity,
        source: Schema,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("schema"))
        fields, handled = self._base_fields(identity, source, children, property_lifecycle=False)
        for child in children:
            if child.name in handled:
                continue
            if child.name == "from_query":
                binding = source.from_query
                result = None
                if binding is not None:
                    ir = self.session.ir
                    root, selected = query_result_selection(ir, binding)
                    result = QueryResultContext(
                        query=binding.query.ref,
                        root=f"#/schemas/{root}",
                        selection_path=binding.selection_path,
                        cardinality=query_result_cardinality(ir, binding),
                        select=[
                            ReadPlanSelectionContext.model_validate(mirror(item))
                            for item in selections(ir, root, selected)
                        ],
                    )
                fields.append(ProjectedField("from_query", project_context_value(result, child)))
            elif child.name == "reuse_source":
                name = identity.ref.removeprefix("#/schemas/")
                fields.append(
                    ProjectedField(
                        "reuse_source", ProjectedScalar(reusable_projection(self.session.ir, name))
                    )
                )
            elif child.name == "role":
                fields.append(ProjectedField("role", _optional_scalar(source.role)))
            elif child.name == "soft_delete":
                fields.append(
                    ProjectedField(
                        "soft_delete",
                        _optional_scalar(
                            soft_delete_marker(
                                self.session.ir, identity.ref.removeprefix("#/schemas/")
                            )
                        ),
                    )
                )
            elif child.name == "unknown_properties":
                fields.append(
                    ProjectedField(
                        "unknown_properties", _optional_scalar(source.unknown_properties)
                    )
                )
            elif child.name == "owners":
                fields.append(
                    ProjectedField(
                        "owners",
                        ProjectedCollection(
                            tuple(
                                self._project_schema_owner(item, child)
                                for item in effective_owners(
                                    self.session.ir, identity.ref.removeprefix("#/schemas/")
                                )
                            )
                        ),
                    )
                )
            elif child.name == "abstract":
                fields.append(ProjectedField("abstract", ProjectedScalar(source.abstract is True)))
            elif child.name == "extends":
                if source.extends is None:
                    fields.append(ProjectedField("extends", ProjectedNull()))
                else:
                    target = self._resolve_schema(source.extends.ref)
                    target_identity = SubjectIdentity(subject="schema", ref=source.extends.ref)
                    fields.append(
                        ProjectedField(
                            "extends",
                            self.project_schema(target_identity, target, child),
                        )
                    )
            elif child.name == "source":
                fields.append(ProjectedField("source", self._project_schema_source(source, child)))
            elif child.name == "views":
                fields.append(
                    self._project_storage_views(
                        identity.ref.removeprefix("#/schemas/"), source, child
                    )
                )
            elif child.name == "field_order":
                declared = [
                    *(source.projection.fields if source.projection else ()),
                    *source.fields,
                ]
                fields.append(
                    ProjectedField(
                        "field_order",
                        ProjectedCollection(
                            tuple(
                                self.names.project(name, child)
                                for name in source.field_order or sorted(declared)
                            )
                        ),
                    )
                )
            elif child.name == "fields":
                schema_name = identity.ref.removeprefix("#/schemas/")
                primary_key = effective_primary_key(self.session.ir, schema_name)
                projected = tuple(
                    self._project_schema_field(
                        name,
                        value,
                        child,
                        owner=schema_name,
                        primary_key=None if primary_key is None else name in primary_key,
                    )
                    for name, value in effective_fields(self.session.ir, schema_name)
                )
                fields.append(ProjectedField("fields", ProjectedCollection(projected)))
            elif child.name == "facets":
                namespace = effective_storage_namespace(
                    self.session.ir, identity.ref.removeprefix("#/schemas/")
                )
                facet_schema = identity.ref.removeprefix("#/schemas/")
                primary_key = effective_primary_key(self.session.ir, facet_schema)
                indexes = effective_storage_indexes(self.session.ir, facet_schema)
                constraints = effective_storage_constraints(self.session.ir, facet_schema)
                lookups = effective_storage_lookups(self.session.ir, facet_schema)
                fields.append(
                    ProjectedField(
                        "facets",
                        self._project_schema_facets(
                            source,
                            namespace,
                            effective_storage_store(self.session.ir, facet_schema),
                            primary_key,
                            indexes,
                            lookups,
                            constraints,
                            child,
                        ),
                    )
                )
            elif child.name == "invariants":
                invariants = effective_invariants(
                    self.session.ir, identity.ref.removeprefix("#/schemas/")
                )
                fields.append(
                    ProjectedField(
                        "invariants",
                        ProjectedCollection(
                            tuple(self._project_invariant(item, child) for item in invariants)
                        ),
                    )
                )
            elif child.name == "examples":
                fields.append(
                    ProjectedField(
                        "examples",
                        ProjectedCollection(
                            tuple(project_canonical_value(item) for item in source.examples or [])
                        ),
                    )
                )
            elif child.name in {"example", "example_sources"}:
                fields.append(
                    project_example_field(
                        self.session.ir,
                        identity.ref.removeprefix("#/schemas/"),
                        child,
                        self._unsupported,
                    )
                )
            else:
                self._unsupported("SchemaContext", child.name)
        return _object(fields)

    def _project_schema_source(
        self,
        source: Schema,
        request: RequestedField,
    ) -> ProjectedObject | ProjectedNull:
        projection = source.projection
        if projection is None:
            return ProjectedNull()
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-source")):
            if child.name == "schema":
                fields.append(
                    ProjectedField(
                        "schema",
                        project_semantic_link(
                            semantic_link_source(projection.source.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "purpose":
                fields.append(ProjectedField("purpose", ProjectedScalar(projection.purpose)))
            elif child.name == "fields":
                fields.append(
                    ProjectedField(
                        "fields",
                        ProjectedCollection(
                            tuple(
                                self._project_schema_source_field(name, mapping.source_field, child)
                                for name, mapping in sorted(projection.fields.items())
                            )
                        ),
                    )
                )
            elif child.name == "policies":
                fields.append(
                    ProjectedField(
                        "policies",
                        ProjectedCollection(
                            tuple(
                                project_semantic_link(
                                    semantic_link_source(item.ref), child, self.names
                                )
                                for item in projection.policies or []
                            )
                        ),
                    )
                )
            else:
                self._unsupported("SchemaSourceContext", child.name)
        return _object(fields)

    def _project_schema_source_field(
        self,
        name: str,
        source_field: str,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-source-field")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
            elif child.name == "source":
                fields.append(ProjectedField("source", self.names.project(source_field, child)))
            else:
                self._unsupported("SchemaSourceFieldContext", child.name)
        return _object(fields)

    def _project_schema_facets(
        self,
        source: Schema,
        namespace: str | None,
        store: str | None,
        primary_key: tuple[str, ...] | None,
        indexes: tuple[SchemaStorageIndex, ...],
        lookups: tuple[SchemaStorageLookup, ...],
        constraints: tuple[SchemaStorageConstraint, ...],
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-facets")):
            if child.name != "storage":
                self._unsupported("SchemaFacetsContext", child.name)
            storage = source.facets.storage if source.facets is not None else None
            fields.append(
                ProjectedField(
                    "storage",
                    ProjectedNull()
                    if storage is None
                    else project_schema_storage(
                        self,
                        storage,
                        namespace,
                        store,
                        primary_key,
                        indexes,
                        lookups,
                        constraints,
                        child,
                    ),
                )
            )
        return _object(fields)

    def _project_storage_predicate(
        self,
        rule: ExpressionRef | None,
        request: RequestedField,
    ) -> ProjectedObject | ProjectedNull:
        if rule is None:
            return ProjectedNull()
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-storage-predicate")):
            if child.name == "rule":
                fields.append(
                    ProjectedField(
                        "rule",
                        self._require_behavior().project_expression_value(
                            SubjectIdentity(subject="expression", ref=rule.ref),
                            self._resolve_expression(rule),
                            child,
                        ),
                    )
                )
            elif child.name == "form":
                fields.append(
                    ProjectedField(
                        "form", self._project_form(invariant_form(self.session.ir, rule), child)
                    )
                )
            else:
                self._unsupported("SchemaStoragePredicateContext", child.name)
        return _object(fields)
