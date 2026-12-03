"""Cost guards for planning and generation on large projects.

Planning used to redo pure work (clash detection over every subject, storage snapshots, pack manifest
parsing, linear scans for artifacts, invocations, representations and workspace files) once per artifact,
so the cost grew with the square of the project size (a 4000-artifact project took minutes). These tests
count how often that work runs, which does not depend on the speed of the machine, and check that lookups
behave exactly as the scans they replaced.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from dryv.contracts.engine import BinaryFile, TextFile, VirtualWorkspace
from dryv.modules.generation.context.projection import storage_snapshots
from dryv.modules.generation.planning.graph import lookup
from dryv.modules.generation.planning.models import (
    FileIdentity,
    GenerationPlan,
    InvocationIdentity,
    PlannedRepresentation,
    RepresentationIndex,
    RepresentationKey,
    SubjectIdentity,
)
from dryv.modules.generation.planning.resolution import expressions
from dryv.modules.semantic.loading.errors import (
    WorkspaceResourceNotFoundError,
    WorkspaceResourceTypeError,
)
from dryv.modules.semantic.loading.workspace import read_workspace_text


def test_clashing_names_are_computed_once_per_indexes(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def compute(indexes: object) -> frozenset[str]:
        calls.append(indexes)
        return frozenset({"name"})

    monkeypatch.setattr(expressions, "_compute_clashing_names", compute)
    monkeypatch.setattr(expressions, "_clashing_cache", None)
    first, second = object(), object()
    for _ in range(500):
        assert expressions._clashing_names(cast(Any, first)) == frozenset({"name"})
    assert len(calls) == 1
    expressions._clashing_names(cast(Any, second))
    assert len(calls) == 2


def test_projection_storage_snapshot_is_computed_once_per_ir_and_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[object, str]] = []

    def compute(ir: object, store: str) -> object:
        calls.append((ir, store))
        return object()

    monkeypatch.setattr(storage_snapshots, "storage_snapshot", compute)
    monkeypatch.setattr(storage_snapshots, "_cache", None)
    ir, other = object(), object()
    results = {
        id(storage_snapshots.request_storage_snapshot(cast(Any, ir), "main")) for _ in range(500)
    }
    assert len(results) == 1 and len(calls) == 1
    storage_snapshots.request_storage_snapshot(cast(Any, ir), "other")
    assert len(calls) == 2
    storage_snapshots.request_storage_snapshot(cast(Any, other), "main")
    assert len(calls) == 3


class _CountingTuple(tuple[Any, ...]):
    iterations = 0

    def __iter__(self) -> Any:
        type(self).iterations += 1
        return super().__iter__()


def test_plan_lookups_scan_the_plan_once_and_keep_first_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lookup, "_cache", None)
    identities = [FileIdentity("p", "o", f"i{n}", "s") for n in range(50)]
    first = SimpleNamespace(identity=identities[0], marker="first")
    duplicate = SimpleNamespace(identity=identities[0], marker="duplicate")
    artifacts = _CountingTuple(
        [first, duplicate] + [SimpleNamespace(identity=i) for i in identities[1:]]
    )
    invocation_id = InvocationIdentity("p", "t", "selection", "x")
    invocations = _CountingTuple([SimpleNamespace(identity=invocation_id)])
    plan = cast(GenerationPlan, SimpleNamespace(artifacts=artifacts, invocations=invocations))
    _CountingTuple.iterations = 0
    for identity in identities * 10:
        assert lookup.artifact_by_identity(plan, identity) is not None
    assert cast(object, lookup.artifact_by_identity(plan, identities[0])) is first
    assert cast(object, lookup.invocation_by_identity(plan, invocation_id)) is invocations[0]
    assert lookup.artifact_by_identity(plan, FileIdentity("p", "o", "missing", "s")) is None
    assert _CountingTuple.iterations == 2  # one pass over artifacts, one over invocations


def test_representation_find_matches_a_scan_and_keeps_the_first_entry() -> None:
    subject_a = SubjectIdentity("schema", "#/schemas/A")
    subject_b = SubjectIdentity("schema", "#/schemas/B")
    invocation = InvocationIdentity("p", "t", "selection", "x")

    def entry(
        pack: str, template: str, subject: SubjectIdentity, tag: str
    ) -> PlannedRepresentation:
        return PlannedRepresentation(
            key=RepresentationKey(pack, template, subject),
            invocation=invocation,
            files=(),
            symbols=(),
        )

    entries = (
        entry("p", "t", subject_a, "1"),
        entry("p", "t", subject_a, "2"),
        entry("p", "u", subject_a, "3"),
        entry("q", "t", subject_b, "4"),
    )
    index = RepresentationIndex(entries)
    assert index.find("p", "t", subject_a) is entries[0]
    assert index.find("p", "u", subject_a) is entries[2]
    assert index.find("q", "t", subject_b) is entries[3]
    assert index.find("q", "t", subject_a) is None
    assert RepresentationIndex(()).find("p", "t", subject_a) is None


def test_read_workspace_text_behaves_like_a_scan() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="a.yaml", content="a"),
            BinaryFile(path="b.bin", content=b"\x00"),
            TextFile(path="c.yaml", content="c"),
        ]
    )
    assert read_workspace_text(workspace, "a.yaml") == "a"
    assert read_workspace_text(workspace, "c.yaml") == "c"
    with pytest.raises(WorkspaceResourceNotFoundError):
        read_workspace_text(workspace, "missing.yaml")
    with pytest.raises(WorkspaceResourceTypeError):
        read_workspace_text(workspace, "b.bin")
    # A different workspace object is indexed afresh, never answered from the previous one.
    other = VirtualWorkspace(files=[TextFile(path="a.yaml", content="changed")])
    assert read_workspace_text(other, "a.yaml") == "changed"
    assert read_workspace_text(workspace, "a.yaml") == "a"
