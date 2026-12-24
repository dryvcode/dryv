from __future__ import annotations

import pytest

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import OutputDefinition
from dryv.engine.contracts.semantic import DryvIR, Feature, FeatureRef, Group, Info, Schema
from dryv.engine.contracts.semantic.foundation.refs import GroupRef
from dryv.engine.modules.generation.planning.models import (
    PartitionAxis,
    PlanningError,
    SelectionPartition,
    SubjectIdentity,
)
from dryv.engine.modules.generation.planning.resolution.expressions import (
    planning_environment,
    resolve_output,
    resolve_planning_text,
)
from dryv.engine.modules.generation.planning.selection import (
    SemanticIndexes,
    build_semantic_indexes,
)


def _indexes() -> tuple[DryvIR, SemanticIndexes]:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="demo",
        info=Info(title="Demo", version="1"),
        groups={"users": Group()},
        schemas={
            "User": Schema(
                group=GroupRef(ref="#/groups/users"),
                feature=FeatureRef(ref="#/features/users"),
            )
        },
        features={"users": Feature(group=GroupRef(ref="#/groups/users"))},
    )
    return ir, build_semantic_indexes(ir)


def test_each_partition_exposes_proven_subject_feature_and_group_names() -> None:
    _, indexes = _indexes()
    partition = SelectionPartition(
        selection_key="schemas",
        subject="schema",
        scope="each",
        axis=PartitionAxis(kind="subject", subject="schema"),
        key="#/schemas/User",
        represented_subjects=(SubjectIdentity(subject="schema", ref="#/schemas/User"),),
    )
    environment = planning_environment(partition, indexes)

    assert (
        resolve_planning_text(
            "$(group.name.kebab)/$(feature.name.kebab)/$(subject.name.kebab)",
            environment=environment,
            field="test",
        )
        == "users/users/user"
    )


def test_aggregate_scope_never_exposes_accidental_scalar_subject() -> None:
    _, indexes = _indexes()
    partition = SelectionPartition(
        selection_key="schemas",
        subject="schema",
        scope="all",
        axis=PartitionAxis(kind="all"),
        key="schemas",
        represented_subjects=(SubjectIdentity(subject="schema", ref="#/schemas/User"),),
    )
    environment = planning_environment(partition, indexes)

    with pytest.raises(PlanningError, match="not structurally available"):
        resolve_planning_text(
            "$(subject.name.kebab)",
            environment=environment,
            field="templates.models.output.name",
        )


def test_static_output_name_and_path_are_non_fatal_warnings() -> None:
    _, indexes = _indexes()
    diagnostics: list[Diagnostic] = []
    output = resolve_output(
        OutputDefinition(name="entity", path=["$(group.name.kebab)"]),
        partition=SelectionPartition(
            selection_key="schemas",
            subject="schema",
            scope="each",
            axis=PartitionAxis(kind="subject", subject="schema"),
            key="#/schemas/User",
            represented_subjects=(SubjectIdentity(subject="schema", ref="#/schemas/User"),),
        ),
        indexes=indexes,
        template_key="entity",
        diagnostics=diagnostics,
    )

    assert output.name == "entity"
    assert output.path == ("users",)
    assert [item.code for item in diagnostics] == [
        "planner.output.static_name",
    ]


@pytest.mark.parametrize("scope", ["MemberAccess", None])
def test_feature_path_preserves_optional_organizational_scope(scope: str | None) -> None:
    from dryv.engine.contracts.generation.packs import Selection
    from dryv.engine.modules.generation.planning.selection import plan_selection_partitions

    original, _ = _indexes()
    ir = original.model_copy(
        update={
            "features": {
                "users": original.features["users"].model_copy(update={"module_scope": scope})
            }
        }
    )
    indexes = build_semantic_indexes(ir)
    for mode in ("each", "collects.feature", "collects.scope"):
        parts = plan_selection_partitions(
            "rows", Selection.model_validate({"subject": "schema", "scope": mode}), indexes
        )
        if mode == "collects.scope" and not scope:
            assert not parts
            continue
        output = resolve_output(
            OutputDefinition(path=["$(group.name.snake)", "$(scope.name.snake)"]),
            partition=parts[0],
            indexes=indexes,
            template_key="entity",
            diagnostics=[],
        )
        assert output.path == (("users", "member_access") if scope else ("users",))
