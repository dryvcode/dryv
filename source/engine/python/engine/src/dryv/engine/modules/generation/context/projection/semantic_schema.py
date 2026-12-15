from __future__ import annotations

from dryv.engine.contracts.semantic.definitions.schemas import (
    Schema,
    SchemaInvariant,
    SchemaStorageConstraint,
    SchemaStorageIndex,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.invariant_forms import (
    InvariantComparison,
    InvariantForm,
    InvariantOperand,
    InvariantTerm,
    invariant_form,
)
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    effective_invariants,
    effective_storage_namespace,
    effective_storage_store,
)
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_primary_key,
    effective_storage_constraints,
    effective_storage_indexes,
)

from . import schema_views
from .classification import project_flags
from .cross_artifact_cache import resolve_schema_projection
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .schema_storage import project_schema_storage
from .semantic_base import _object, _optional_scalar, json_text, project_canonical_value
from .semantic_schema_examples import project_example_field
from .semantic_schema_fields import SemanticSchemaFieldProjector


class SemanticSchemaProjector(SemanticSchemaFieldProjector):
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
            if child.name == "role":
                fields.append(ProjectedField("role", _optional_scalar(source.role)))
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
                fields.append(
                    ProjectedField(
                        "facets",
                        self._project_schema_facets(
                            source,
                            namespace,
                            effective_storage_store(self.session.ir, facet_schema),
                            primary_key,
                            indexes,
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

    def _project_invariant(
        self,
        source: SchemaInvariant,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schema-invariant")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(source.name, child)))
            elif child.name == "description":
                fields.append(ProjectedField("description", _optional_scalar(source.description)))
            elif child.name == "message":
                fields.append(ProjectedField("message", _optional_scalar(source.message)))
            elif child.name == "message_json":
                fields.append(
                    ProjectedField(
                        "message_json",
                        ProjectedNull()
                        if source.message is None
                        else ProjectedScalar(json_text(source.message)),
                    )
                )
            elif child.name == "form":
                form = invariant_form(self.session.ir, source.rule)
                fields.append(ProjectedField("form", self._project_form(form, child)))
            elif child.name == "rule":
                fields.append(
                    ProjectedField(
                        "rule",
                        self._require_behavior().project_expression_value(
                            SubjectIdentity(subject="expression", ref=source.rule.ref),
                            self._resolve_expression(source.rule),
                            child,
                        ),
                    )
                )
            else:
                self._unsupported("SchemaInvariantContext", child.name)
        return _object(fields)

    def _project_form(self, form: InvariantForm, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("invariant-form")):
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "invariant-form-classification",
                            frozenset({form.kind.replace("-", "_")}),
                        ),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(form.kind)))
            elif child.name == "comparisons":
                fields.append(
                    ProjectedField(
                        "comparisons",
                        ProjectedCollection(
                            tuple(
                                self._project_comparison(item, child) for item in form.comparisons
                            )
                        ),
                    )
                )
            elif child.name == "groups":
                fields.append(
                    ProjectedField(
                        "groups",
                        ProjectedCollection(
                            tuple(
                                _object(
                                    [
                                        ProjectedField(
                                            "comparisons",
                                            ProjectedCollection(
                                                tuple(
                                                    self._project_comparison(item, grandchild)
                                                    for item in group
                                                )
                                            ),
                                        )
                                        for grandchild in requested_children(
                                            child, ContextTypeRef("invariant-group")
                                        )
                                    ]
                                )
                                for group in form.groups
                            )
                        ),
                    )
                )
            else:
                self._unsupported("InvariantFormContext", child.name)
        return _object(fields)

    def _project_comparison(
        self, comparison: InvariantComparison, request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("invariant-comparison")):
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "comparison-classification",
                            frozenset({comparison.operator.replace("-", "_")}),
                        ),
                    )
                )
            elif child.name == "operator":
                fields.append(ProjectedField("operator", ProjectedScalar(comparison.operator)))
            elif child.name in {"left", "right"}:
                operand = comparison.left if child.name == "left" else comparison.right
                fields.append(ProjectedField(child.name, self._project_operand(operand, child)))
            else:
                self._unsupported("InvariantComparisonContext", child.name)
        return _object(fields)

    def _project_operand(
        self, operand: InvariantOperand | InvariantTerm, request: RequestedField
    ) -> ProjectedObject:
        context_type = (
            "invariant-term" if isinstance(operand, InvariantTerm) else "invariant-operand"
        )
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef(context_type)):
            if child.name == "is" and isinstance(operand, InvariantOperand):
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "operand-classification",
                            frozenset({operand.kind}),
                        ),
                    )
                )
            elif child.name == "operator_is" and isinstance(operand, InvariantOperand):
                fields.append(
                    ProjectedField(
                        "operator_is",
                        project_flags(
                            child,
                            "arithmetic-classification",
                            frozenset()
                            if operand.operator is None
                            else frozenset({operand.operator}),
                        ),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(operand.kind)))
            elif child.name == "field":
                fields.append(
                    ProjectedField(
                        "field",
                        ProjectedNull()
                        if operand.field is None
                        else self.names.project(operand.field, child),
                    )
                )
            elif child.name == "value":
                fields.append(
                    ProjectedField(
                        "value",
                        ProjectedNull()
                        if operand.value is None
                        else project_canonical_value(operand.value),
                    )
                )
            elif child.name == "value_json":
                fields.append(
                    ProjectedField(
                        "value_json",
                        ProjectedNull()
                        if operand.value is None
                        else ProjectedScalar(json_text(operand.value)),
                    )
                )
            elif child.name == "operator" and isinstance(operand, InvariantOperand):
                fields.append(ProjectedField("operator", _optional_scalar(operand.operator)))
            elif child.name == "terms" and isinstance(operand, InvariantOperand):
                fields.append(
                    ProjectedField(
                        "terms",
                        ProjectedCollection(
                            tuple(self._project_operand(item, child) for item in operand.terms)
                        ),
                    )
                )
            else:
                self._unsupported(type(operand).__name__ + "Context", child.name)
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
                        self, storage, namespace, store, primary_key, indexes, constraints, child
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
