from __future__ import annotations

from dryv.engine.contracts.semantic.definitions.schemas import (
    SchemaInvariant,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.invariant_forms import (
    InvariantComparison,
    InvariantForm,
    InvariantOperand,
    InvariantTerm,
    invariant_form,
)

from .classification import project_flags
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children
from .semantic_base import _object, _optional_scalar, json_text, project_canonical_value
from .semantic_schema_fields import SemanticSchemaFieldProjector


class SchemaInvariantProjector(SemanticSchemaFieldProjector):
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
