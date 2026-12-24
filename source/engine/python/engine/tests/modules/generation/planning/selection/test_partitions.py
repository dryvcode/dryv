from __future__ import annotations

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import Selection, SelectionFilter, SelectionFilterClause
from dryv.engine.contracts.semantic import DryvIR, Feature, FeatureRef, Group, Info, Schema
from dryv.engine.contracts.semantic.foundation.refs import GroupRef
from dryv.engine.modules.generation.planning.selection import (
    build_semantic_indexes,
    plan_selection_partitions,
)

_USERS = GroupRef(ref="#/groups/users")
_BILLING = GroupRef(ref="#/groups/billing")
_USERS_FEATURE = FeatureRef(ref="#/features/users")
_BILLING_FEATURE = FeatureRef(ref="#/features/billing")


def _ir() -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="demo",
        info=Info(title="Demo", version="1"),
        groups={"users": Group(), "billing": Group()},
        schemas={
            "User": Schema(group=_USERS, feature=_USERS_FEATURE, tags=["public"]),
            "Session": Schema(group=_USERS, feature=_USERS_FEATURE, tags=["public"]),
            "Invoice": Schema(group=_BILLING, feature=_BILLING_FEATURE, tags=["public"]),
            "Ledger": Schema(group=_BILLING, tags=["public"]),
        },
        features={
            "users": Feature(group=_USERS),
            "billing": Feature(group=_BILLING),
        },
    )


def test_each_all_and_collection_partitions_are_structural() -> None:
    indexes = build_semantic_indexes(_ir())

    each = plan_selection_partitions(
        "schemas",
        Selection(subject="schema", scope="each"),
        indexes,
    )
    assert [item.axis.stable_id for item in each] == ["subject:schema"] * 4
    assert [item.represented_subjects[0].local_name for item in each] == [
        "Invoice",
        "Ledger",
        "Session",
        "User",
    ]

    all_partition = plan_selection_partitions(
        "schemas",
        Selection(subject="schema", scope="all"),
        indexes,
    )
    assert len(all_partition) == 1
    assert all_partition[0].axis.kind == "all"
    assert [item.local_name for item in all_partition[0].represented_subjects] == [
        "Invoice",
        "Ledger",
        "Session",
        "User",
    ]

    notes: list[Diagnostic] = []
    by_feature = plan_selection_partitions(
        "schemas",
        Selection(subject="schema", scope="collects.feature"),
        indexes,
        notes,
    )
    assert [item.key for item in by_feature] == [
        "#/features/billing",
        "#/features/users",
    ]
    assert [
        [subject.local_name for subject in item.represented_subjects] for item in by_feature
    ] == [["Invoice"], ["Session", "User"]]
    assert [(note.severity, note.code) for note in notes] == [
        ("info", "planner.partition.feature_owner_absent")
    ]
    assert "#/schemas/Ledger" in notes[0].message

    by_group = plan_selection_partitions(
        "schemas",
        Selection(subject="schema", scope="collects.group"),
        indexes,
    )
    assert [item.key for item in by_group] == [
        "#/groups/billing",
        "#/groups/users",
    ]
    assert [[subject.local_name for subject in item.represented_subjects] for item in by_group] == [
        ["Invoice", "Ledger"],
        ["Session", "User"],
    ]


def test_zero_match_behavior_is_locked() -> None:
    indexes = build_semantic_indexes(_ir())
    no_match = Selection(
        subject="schema",
        scope="each",
        filter=SelectionFilter(all=SelectionFilterClause(tags=["missing"])),
    )
    assert plan_selection_partitions("none", no_match, indexes) == ()

    all_no_match = no_match.model_copy(update={"scope": "all"})
    partitions = plan_selection_partitions("none", all_no_match, indexes)
    assert len(partitions) == 1
    assert partitions[0].represented_subjects == ()

    feature_no_match = no_match.model_copy(update={"scope": "collects.feature"})
    assert plan_selection_partitions("none", feature_no_match, indexes) == ()

    group_no_match = no_match.model_copy(update={"scope": "collects.group"})
    assert plan_selection_partitions("none", group_no_match, indexes) == ()


def test_named_scopes_do_not_merge_groups_or_capture_group_rows() -> None:
    from dryv.engine.contracts.generation.usage.packs import ActivationFilter
    from dryv.engine.modules.generation.planning.selection.applications import _select_indexes

    ir = _ir()
    ir = ir.model_copy(
        update={
            "features": {
                key: feature.model_copy(update={"module_scope": "Accounts"})
                for key, feature in ir.features.items()
            }
        }
    )
    indexes = build_semantic_indexes(ir)
    diagnostics: list[Diagnostic] = []
    selection = Selection(subject="schema", scope="collects.scope")
    parts = plan_selection_partitions("rows", selection, indexes, diagnostics)
    assert [part.key for part in parts] == ["billing.Accounts", "users.Accounts"]
    assert len(diagnostics) == 1 and "Ledger" in diagnostics[0].message
    for named in (
        ActivationFilter(scope=["billing.Accounts"]),
        ActivationFilter(feature=["billing"]),
    ):
        selected = _select_indexes(indexes, "rows", named)
        assert [
            s.identity.local_name
            for s in selected.selection.subjects
            if s.identity.subject == "schema"
        ] == ["Invoice"]


def test_sibling_scope_and_feature_collisions_are_diagnosed_before_rendering() -> None:
    import pytest

    from dryv.engine.modules.generation.planning.models import PlanningError

    ir = _ir()
    ir.features["users.First"] = Feature(group=_USERS, module_scope="OrderInfo")
    ir.features["users.Second"] = Feature(group=_USERS, module_scope="OrderInfo")
    assert (
        build_semantic_indexes(ir).ownership.scope_by_feature["#/features/users.Second"]
        == "users.OrderInfo"
    )
    for collision in (
        {"users.Third": Feature(group=_USERS, module_scope="order_info")},
        {"users.OrderInfo": Feature(group=_USERS)},
    ):
        duplicate = ir.model_copy(update={"features": {**ir.features, **collision}})
        with pytest.raises(PlanningError, match="order_info"):
            build_semantic_indexes(duplicate)
