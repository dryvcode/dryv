"""The paging a read declares, as the plans packs read."""

from __future__ import annotations

from typing import TypedDict

from dryv.engine.contracts.generation.context.persistence import (
    DynamicInputPlan,
    DynamicPlan,
    KeysetPlan,
    PagePlan,
    PagesPlan,
)
from dryv.engine.contracts.semantic.definitions.queries import Query, QueryDynamicInput


class PagingPlans(TypedDict):
    page: PagePlan | None
    keyset: KeysetPlan | None
    pages: PagesPlan | None


def paging_plans(query: Query) -> PagingPlans:
    """`page`, `keyset` and `pages` of a read plan; at most one is set."""
    return {
        "page": None
        if query.page is None
        else PagePlan(
            limit=query.page.limit,
            offset=query.page.offset,
            max_limit=query.page.max_limit,
            default_limit=query.page.default_limit,
        ),
        "keyset": None
        if query.keyset is None
        else KeysetPlan(
            limit=query.keyset.limit,
            after=query.keyset.after,
            max_limit=query.keyset.max_limit,
            default_limit=query.keyset.default_limit,
        ),
        "pages": None
        if query.pages is None
        else PagesPlan(
            page=query.pages.page,
            size=query.pages.size,
            max_size=query.pages.max_size,
            default_size=query.pages.default_size,
        ),
    }


def _input_plan(item: QueryDynamicInput | None) -> DynamicInputPlan | None:
    if item is None:
        return None
    return DynamicInputPlan(parameter=item.parameter, fields=[field.field for field in item.fields])


def dynamic_plan(query: Query) -> DynamicPlan | None:
    """What a caller may sort, search and select by at request time."""
    if query.dynamic is None:
        return None
    return DynamicPlan(
        sort=_input_plan(query.dynamic.sort),
        search=_input_plan(query.dynamic.search),
        select=_input_plan(query.dynamic.select),
    )
