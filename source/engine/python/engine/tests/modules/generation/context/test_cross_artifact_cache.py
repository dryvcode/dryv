"""Schema projections are shared between artifacts only when nothing per-artifact can change them."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from dryv.engine.modules.generation.context.projection.cross_artifact_cache import (
    ProjectionCache,
    is_shareable,
    resolve_schema_projection,
)
from dryv.engine.modules.generation.context.projection.models import ProjectedObject
from dryv.engine.modules.generation.context.projection.requests import RequestedField
from dryv.engine.modules.generation.context.projection.state import ProjectionState


def _field(name: str, *children: RequestedField, subtree: bool = False) -> RequestedField:
    return RequestedField(
        name=name, collection=False, requested=True, subtree=subtree, children=tuple(children)
    )


def _session(activation: str, ir: object, cache: ProjectionCache) -> Any:
    return SimpleNamespace(
        pack=SimpleNamespace(activation=activation),
        ir=ir,
        shared_projections=cache,
        state=ProjectionState(),
    )


def test_requests_that_reach_generated_or_a_whole_subtree_are_not_shared() -> None:
    assert is_shareable(_field("schema", _field("name"), _field("fields", _field("type"))))
    assert not is_shareable(_field("schema", _field("generated", _field("path"))))
    assert not is_shareable(_field("schema", _field("fields", _field("generated"))))
    assert not is_shareable(_field("schema", subtree=True))
    assert not is_shareable(_field("schema", _field("fields", subtree=True)))


def test_a_projection_is_shared_by_pack_and_ir_and_computed_once() -> None:
    cache = ProjectionCache(mode="on")
    ir, other_ir = object(), object()
    request = _field("schema", _field("name"))
    computed: list[str] = []

    def compute_for(label: str) -> Any:
        def compute() -> ProjectedObject:
            computed.append(label)
            return ProjectedObject()

        return compute

    first = resolve_schema_projection(
        _session("a", ir, cache), "#/schemas/User", request, compute_for("1")
    )
    again = resolve_schema_projection(
        _session("a", ir, cache), "#/schemas/User", request, compute_for("2")
    )
    assert again is first and computed == ["1"]
    resolve_schema_projection(_session("b", ir, cache), "#/schemas/User", request, compute_for("3"))
    resolve_schema_projection(
        _session("a", other_ir, cache), "#/schemas/User", request, compute_for("4")
    )
    resolve_schema_projection(
        _session("a", ir, cache), "#/schemas/Admin", request, compute_for("5")
    )
    assert computed == ["1", "3", "4", "5"]


def test_requests_that_reach_generated_are_computed_for_every_artifact() -> None:
    cache = ProjectionCache(mode="on")
    request = _field("schema", _field("generated"))
    computed: list[int] = []

    def compute() -> ProjectedObject:
        computed.append(1)
        return ProjectedObject()

    for _ in range(3):
        resolve_schema_projection(
            _session("a", object(), cache), "#/schemas/User", request, compute
        )
    assert len(computed) == 3


def test_off_mode_never_shares_and_verify_mode_rejects_a_stale_entry() -> None:
    from dryv.engine.modules.generation.context.projection.models import (
        ProjectedField,
        ProjectedScalar,
    )
    from dryv.engine.modules.generation.context.projection.session_error import (
        ContextProjectionError,
    )

    ir = object()
    request = _field("schema", _field("name"))
    off = ProjectionCache(mode="off")
    calls: list[int] = []

    def compute() -> ProjectedObject:
        calls.append(1)
        return ProjectedObject()

    for _ in range(2):
        resolve_schema_projection(_session("a", ir, off), "#/schemas/User", request, compute)
    assert len(calls) == 2

    verify = ProjectionCache(mode="verify")
    stale = ProjectedObject((ProjectedField("name", ProjectedScalar("old")),))
    verify.put(("a", id(ir), "#/schemas/User", request), stale)
    with pytest.raises(ContextProjectionError):
        resolve_schema_projection(
            cast(Any, _session("a", ir, verify)), "#/schemas/User", request, compute
        )
