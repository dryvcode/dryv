from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Policy
from dryv.engine.contracts.semantic.definitions.expressions import (
    ArithmeticExpression,
    ComparisonExpression,
    ContextExpression,
    DateExpression,
    DateTimeExpression,
    DurationExpression,
    EmptyExpression,
    ExistsExpression,
    Expression,
    ExpressionNode,
    ExpressionValue,
    InstantExpression,
    InTimeZoneExpression,
    LiteralExpression,
    LogicalExpression,
    NowExpression,
    NullExpression,
    SpatialExpression,
    TextExpression,
    TimeExpression,
    UnaryExpression,
    YearMonthExpression,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef, PolicyRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

from .behavior_base import BehaviorProjectionBase, _object, _optional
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
from .semantic_base import project_canonical_value
from .session_error import ContextProjectionError


class BehaviorExpressionProjector(BehaviorProjectionBase):
    def project_expression_value(
        self,
        identity: SubjectIdentity,
        source: Expression,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("expression"))
        fields, handled = self._metadata(identity, source, request, "expression")
        for child in children:
            if child.name in handled:
                continue
            if child.name == "node":
                fields.append(
                    ProjectedField("node", self._project_expression_node(source.value, child))
                )
            elif child.name == "unknown":
                fields.append(
                    ProjectedField(
                        "unknown",
                        ProjectedNull()
                        if source.unknown is None
                        else ProjectedScalar(source.unknown),
                    )
                )
            else:
                self._unsupported("ExpressionContext", child.name)
        return _object(fields)

    def _project_expression_node(
        self,
        source: ExpressionValue,
        request: RequestedField,
    ) -> ProjectedObject:
        node = source.root
        kind = self._expression_kind(node)
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("expression-node")):
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(kind)))
            elif child.name == "value":
                fields.append(ProjectedField("value", self._expression_value(node, child)))
            elif child.name == "context":
                context_value = node.context if isinstance(node, ContextExpression) else None
                fields.append(ProjectedField("context", _optional(context_value)))
            elif child.name == "path":
                path = node.path if isinstance(node, ContextExpression) else None
                fields.append(
                    ProjectedField(
                        "path",
                        ProjectedNull()
                        if path is None
                        else self._project_semantic_path(path, child),
                    )
                )
            elif child.name == "operator":
                operator = (
                    node.operator
                    if isinstance(
                        node,
                        (
                            ComparisonExpression,
                            ArithmeticExpression,
                            LogicalExpression,
                            UnaryExpression,
                        ),
                    )
                    else None
                )
                fields.append(ProjectedField("operator", _optional(operator)))
            elif child.name == "values":
                values = (
                    node.values
                    if isinstance(node, (ArithmeticExpression, LogicalExpression))
                    else []
                )
                fields.append(
                    ProjectedField(
                        "values",
                        ProjectedCollection(
                            tuple(self._project_expression_node(item, child) for item in values)
                        ),
                    )
                )
            elif child.name == "left":
                left = node.left if isinstance(node, ComparisonExpression) else None
                fields.append(
                    ProjectedField(
                        "left",
                        ProjectedNull()
                        if left is None
                        else self._project_expression_node(left, child),
                    )
                )
            elif child.name == "right":
                right = (
                    node.right
                    if isinstance(node, ComparisonExpression)
                    else node.operand
                    if isinstance(node, TextExpression)
                    else None
                )
                fields.append(
                    ProjectedField(
                        "right",
                        ProjectedNull()
                        if right is None
                        else self._project_expression_node(right, child),
                    )
                )
            elif child.name == "field":
                fields.append(
                    ProjectedField(
                        "field",
                        _optional(node.field if isinstance(node, SpatialExpression) else None),
                    )
                )
            elif child.name == "function":
                function = (
                    node.function
                    if isinstance(
                        node,
                        (
                            NowExpression,
                            NullExpression,
                            EmptyExpression,
                            ExistsExpression,
                            TextExpression,
                            SpatialExpression,
                            InTimeZoneExpression,
                            DateExpression,
                            TimeExpression,
                            DateTimeExpression,
                            InstantExpression,
                            YearMonthExpression,
                        ),
                    )
                    else None
                )
                fields.append(ProjectedField("function", _optional(function)))
            elif child.name == "time_zone":
                time_zone = node.time_zone if isinstance(node, InTimeZoneExpression) else None
                fields.append(ProjectedField("time_zone", _optional(time_zone)))
            elif child.name == "duration":
                duration = node.duration if isinstance(node, DurationExpression) else None
                fields.append(
                    ProjectedField(
                        "duration",
                        ProjectedNull()
                        if duration is None
                        else self.semantic.project_duration(duration, child),
                    )
                )
            elif child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        ProjectedNull()
                        if not isinstance(node, ExpressionRef)
                        else project_semantic_link(
                            semantic_link_source(node.ref), child, self.names
                        ),
                    )
                )
        return _object(fields)

    def _expression_kind(self, node: ExpressionNode) -> str:
        if isinstance(node, LiteralExpression):
            return "literal"
        if isinstance(node, ContextExpression):
            return "context"
        if isinstance(node, DurationExpression):
            return "duration"
        if isinstance(node, ComparisonExpression):
            return "comparison"
        if isinstance(node, ArithmeticExpression):
            return "arithmetic"
        if isinstance(node, LogicalExpression):
            return "logical"
        if isinstance(node, UnaryExpression):
            return "unary"
        if isinstance(
            node,
            (
                NowExpression,
                NullExpression,
                EmptyExpression,
                ExistsExpression,
                TextExpression,
                SpatialExpression,
                InTimeZoneExpression,
                DateExpression,
                TimeExpression,
                DateTimeExpression,
                InstantExpression,
                YearMonthExpression,
            ),
        ):
            return "function"
        if isinstance(node, ExpressionRef):
            return "reference"
        raise ContextProjectionError(
            "context.projection.expression_unsupported",
            f"unsupported expression node {type(node).__name__}",
        )

    def _expression_value(
        self,
        node: ExpressionNode,
        request: RequestedField,
    ) -> ProjectedValue:
        if isinstance(node, LiteralExpression):
            return project_canonical_value(node.value)
        if isinstance(
            node,
            (
                UnaryExpression,
                NullExpression,
                EmptyExpression,
                ExistsExpression,
                TextExpression,
                InTimeZoneExpression,
                DateExpression,
                TimeExpression,
                DateTimeExpression,
                InstantExpression,
                YearMonthExpression,
            ),
        ):
            return self._project_expression_node(node.value, request)
        return ProjectedNull()

    def _project_semantic_path(
        self,
        path: list[str],
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("semantic-path")):
            if child.name == "segments":
                fields.append(
                    ProjectedField(
                        "segments",
                        ProjectedCollection(tuple(ProjectedScalar(item) for item in path)),
                    )
                )
            elif child.name == "dotted":
                fields.append(ProjectedField("dotted", ProjectedScalar(".".join(path))))
            elif child.name == "snake":
                snake = ".".join(self.names.value(item, "snake") for item in path)
                fields.append(ProjectedField("snake", ProjectedScalar(snake)))
        return _object(fields)

    def project_policy(
        self,
        identity: SubjectIdentity,
        source: Policy,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("policy"))
        fields, handled = self._metadata(identity, source, request, "policy")
        for child in children:
            if child.name in handled:
                continue
            if child.name == "context":
                fields.append(
                    ProjectedField("context", self._project_policy_context(source, child))
                )
            elif child.name == "rule":
                fields.append(
                    ProjectedField(
                        "rule",
                        ProjectedNull()
                        if source.rule is None
                        else project_semantic_link(
                            semantic_link_source(source.rule.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "decides":
                fields.append(
                    ProjectedField(
                        "decides",
                        ProjectedNull()
                        if source.decides is None
                        else project_semantic_link(
                            semantic_link_source(source.decides.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "custom":
                fields.append(ProjectedField("custom", ProjectedScalar(source.custom is True)))
            elif child.name == "includes":
                links = tuple(
                    project_semantic_link(semantic_link_source(item.ref), child, self.names)
                    for item in source.includes or []
                )
                fields.append(ProjectedField("includes", ProjectedCollection(links)))
            else:
                self._unsupported("PolicyContext", child.name)
        return _object(fields)

    def _project_policy_context(
        self,
        source: Policy,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("policy-value")):
            values = (
                source.context.requires
                if child.name == "requires" and source.context is not None
                else source.context.provides
                if child.name == "provides" and source.context is not None
                else None
            )
            items = []
            for name, value in sorted((values or {}).items()):
                item_fields: list[ProjectedField] = []
                for requested in requested_children(child, ContextTypeRef("policy-value-entry")):
                    if requested.name == "name":
                        item_fields.append(
                            ProjectedField("name", self.names.project(name, requested))
                        )
                    elif requested.name == "value":
                        item_fields.append(
                            ProjectedField(
                                "value",
                                project_semantic_link(
                                    semantic_link_source(value.ref),
                                    requested,
                                    self.names,
                                ),
                            )
                        )
                # The resolved value keeps property/schema types available to typed policy interfaces.
                for requested in requested_children(child, ContextTypeRef("policy-value-entry")):
                    if requested.name == "resolved":
                        item_fields.append(
                            ProjectedField(
                                "resolved", self.semantic.project_value_ref(value, requested)
                            )
                        )
                items.append(_object(item_fields))
            fields.append(ProjectedField(child.name, ProjectedCollection(tuple(items))))
        return _object(fields)

    def project_policy_ref(
        self,
        source: PolicyRef,
        request: RequestedField,
    ) -> ProjectedObject:
        key = source.ref.removeprefix("#/policies/")
        policy = self.session.ir.policies.get(key)
        if policy is None:
            raise ContextProjectionError(
                "context.reference.invalid",
                f"policy reference {source.ref!r} does not resolve",
            )
        return self.project_policy(
            SubjectIdentity(subject="policy", ref=source.ref),
            policy,
            request,
        )
