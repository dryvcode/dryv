"""The read and write plans as typed context, and a projector for context models in general."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeAlias

from pydantic import BaseModel

from dryv.engine.contracts.generation.context import persistence as plans
from dryv.engine.contracts.generation.context import read_plan as contexts
from dryv.engine.contracts.generation.context.common import NameContext
from dryv.engine.modules.generation.context.catalogue import context_type_key
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .behavior_base import _object
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .naming import NameProjector
from .requests import RequestedField, requested_children
from .semantic_base import json_text

_CONTEXT_FOR: dict[type[BaseModel], type[BaseModel]] = {
    plans.RulePlan: contexts.ReadPlanRuleContext,
    plans.FailurePlan: contexts.ReadPlanFailureContext,
    plans.JoinPairPlan: contexts.ReadPlanJoinContext,
    plans.PathStepPlan: contexts.ReadPlanStepContext,
    plans.ColumnPlan: contexts.ReadPlanColumnContext,
    plans.PredicatePlan: contexts.ReadPlanPredicateContext,
    plans.OrderPlan: contexts.ReadPlanOrderContext,
    plans.SelectionPlan: contexts.ReadPlanSelectionContext,
    plans.SourcePlan: contexts.ReadPlanSourceContext,
    plans.ParameterPlan: contexts.ReadPlanParameterContext,
    plans.PagePlan: contexts.ReadPlanPageContext,
    plans.PagesPlan: contexts.ReadPlanPagesContext,
    plans.KeysetPlan: contexts.ReadPlanKeysetContext,
    plans.DynamicInputPlan: contexts.ReadPlanDynamicInputContext,
    plans.DynamicPlan: contexts.ReadPlanDynamicContext,
    plans.FullTextPlan: contexts.ReadPlanFullTextContext,
    plans.SearchOrderPlan: contexts.ReadPlanSearchOrderContext,
    plans.ReadPlan: contexts.ReadPlanQueryContext,
    plans.AssignmentPlan: contexts.ReadPlanAssignmentContext,
    plans.WritePlan: contexts.ReadPlanWriteContext,
}


MirrorValue: TypeAlias = (
    str
    | int
    | float
    | bool
    | BaseModel
    | Sequence[BaseModel]
    | list["MirrorValue"]
    | dict[str, str]
    | None
)


_NAMER = NameProjector()


def _names(raw: str) -> NameContext:
    value = _NAMER.value
    return NameContext(
        raw=raw,
        local=value(raw, "local"),
        qualified=value(raw, "qualified"),
        camel=value(raw, "camel"),
        pascal=value(raw, "pascal"),
        snake=value(raw, "snake"),
        kebab=value(raw, "kebab"),
        constant=value(raw, "constant"),
        title=value(raw, "title"),
    )


def _name_of(plan: BaseModel) -> str:
    if isinstance(plan, (plans.SelectionPlan, plans.ParameterPlan)):
        return plan.name
    raise TypeError(f"{type(plan).__name__} has no name")


def _convert(value: MirrorValue) -> MirrorValue:
    if isinstance(value, BaseModel):
        return mirror(value) if type(value) in _CONTEXT_FOR else value
    if isinstance(value, list):
        return [_convert(item) for item in value]
    return value


def _named(value: dict[str, str]) -> list[contexts.ReadPlanNamedContext]:
    return [
        contexts.ReadPlanNamedContext(name=name, names=_names(name), value=str(item))
        for name, item in value.items()
    ]


def mirror(plan: BaseModel) -> BaseModel:
    """The context model that mirrors one plan model."""

    context = _CONTEXT_FOR[type(plan)]
    data: dict[str, MirrorValue] = {}
    if isinstance(plan, plans.ReadPlan):
        data["paging"] = (
            "keyset" if plan.keyset else "pages" if plan.pages else "offset" if plan.page else None
        )
    for name in context.model_fields:
        if name.endswith("_json"):
            source = getattr(plan, name.removesuffix("_json"))
            data[name] = None if source is None else json_text(source)
        elif name in data:
            continue
        elif name == "names":
            data[name] = _names(
                plan.field if isinstance(plan, plans.ColumnPlan) else _name_of(plan)
            )
        elif name == "source_names" and isinstance(plan, plans.PathStepPlan):
            data[name] = _names(plan.source_field)
        elif name == "target_names" and isinstance(plan, plans.PathStepPlan):
            data[name] = _names(plan.target_field)
        elif name == "target_names" and isinstance(plan, plans.SelectionPlan):
            data[name] = None if plan.target_field is None else _names(plan.target_field)
        elif name == "field_names" and isinstance(plan, plans.DynamicInputPlan):
            data[name] = [_names(item) for item in plan.fields]
        elif isinstance(plan, plans.ReadPlan) and name == "full_text":
            data[name] = None if plan.full_text is None else mirror_full_text(plan.full_text)
        else:
            source = getattr(plan, name)
            if source is None and (
                name == "returning" or (name == "envelope" and isinstance(plan, plans.ReadPlan))
            ):
                data[name] = []
            elif isinstance(source, dict):
                data[name] = _named(source)
            else:
                data[name] = _convert(source)
    return context(**data)


def mirror_full_text(plan: plans.FullTextPlan) -> contexts.ReadPlanFullTextContext:
    return contexts.ReadPlanFullTextContext(
        parameter=plan.parameter,
        fields=plan.fields,
        facets=_named(dict(plan.facets)),
        sort=plan.sort,
        orders=[
            contexts.ReadPlanSearchOrderContext(
                name=name, kind=order.kind, field=order.field, direction=order.direction
            )
            for name, order in plan.orders.items()
        ],
    )


def project_context_model(value: BaseModel, request: RequestedField) -> ProjectedObject:
    """A context model as projected fields, down to the requested paths."""

    reference = ContextTypeRef(context_type_key(type(value)))
    return _object(
        [
            ProjectedField(child.name, project_context_value(getattr(value, child.name), child))
            for child in requested_children(request, reference)
        ]
    )


def project_context_value(value: object, request: RequestedField) -> ProjectedValue:
    if value is None:
        return ProjectedNull()
    if isinstance(value, BaseModel):
        return project_context_model(value, request)
    if isinstance(value, list):
        return ProjectedCollection(tuple(project_context_value(item, request) for item in value))
    if isinstance(value, (str, int, float, bool)):
        return ProjectedScalar(value)
    raise TypeError(f"cannot project {type(value).__name__}")
