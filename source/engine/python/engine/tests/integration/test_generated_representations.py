from __future__ import annotations

from typing import Any, cast

import pytest

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import (
    ContextProjectionError,
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.planning import GenerationPlan, plan_project
from dryv.engine.modules.generation.planning.models import PlannedFileArtifact
from dryv.engine.modules.generation.templates.paths import validate_requirements
from dryv.engine.modules.generation.templates.preparation import build_invocation_envelope
from tests.integration.test_real_pack_proofs import _project


def _context(
    project: EngineProject,
    plan: GenerationPlan,
    artifact: PlannedFileArtifact,
    *paths: str,
) -> dict[str, Any]:
    requirements = validate_requirements(
        ContextRequirementSet(
            exact=tuple(ExactContextRequirement(path=path) for path in sorted(paths))
        ),
        build_invocation_envelope(project, plan, artifact),
    )
    return cast(
        dict[str, Any],
        DemandDrivenContextProjector().project(project, plan, artifact, requirements).root,
    )


def _nest() -> tuple[EngineProject, GenerationPlan, PlannedFileArtifact]:
    project = _project("nestjs")
    plan = plan_project(project)
    assert plan.success, [item.message for item in plan.diagnostics]
    controller = next(
        item for item in plan.artifacts if item.workspace_path.endswith(".controller.ts")
    )
    return project, plan, controller


def test_dependency_groups_split_bound_slots_and_project_only_requested_groups() -> None:
    project, plan, controller = _nest()
    context = _context(project, plan, controller, "file.dependency_groups.schema_validation[].slot")
    groups = context["file"]["dependency_groups"]
    assert set(groups) == {"schema_validation"}
    assert groups["schema_validation"]
    assert {item["slot"] for item in groups["schema_validation"]} == {"schema.validation"}

    expected = [
        item.producer_path
        for item in controller.generated_dependencies
        if item.slot == "schema.persistence"
    ]
    persistence = _context(
        project, plan, controller, "file.dependency_groups.schema_persistence[].path.workspace"
    )["file"]["dependency_groups"]["schema_persistence"]
    assert [item["path"]["workspace"] for item in persistence] == list(dict.fromkeys(expected))


def test_generated_lookups_resolve_one_representation_per_slot() -> None:
    project, plan, controller = _nest()
    context = _context(
        project,
        plan,
        controller,
        "operations[].input.value.generated.schema_validation.symbol",
        "operations[].input.value.generated.schema_persistence.symbol",
        "operations[].input.value.generated.same_pack[].symbol",
    )
    schema_inputs = [
        item["input"]["value"]
        for item in context["operations"]
        if item["input"] is not None and item["input"]["value"] is not None
    ]
    assert schema_inputs
    for value in schema_inputs:
        generated = value["generated"]
        assert generated["schema_validation"]["symbol"].endswith("Dto")
        # A request schema has no entity, and the controller pack has no representation of it.
        assert generated["schema_persistence"] is None
        assert generated["same_pack"] == []


def test_generated_is_bounded_to_the_current_file_dependencies() -> None:
    project, plan, controller = _nest()
    visible = {item.producer.subject.ref for item in controller.generated_dependencies}
    context = _context(
        project, plan, controller, "operations[].output.value.generated.all[].target.name.raw"
    )
    for operation in context["operations"]:
        output = operation["output"]
        if output is None:
            continue
        for item in output["value"]["generated"]["all"]:
            assert any(ref.endswith(item["target"]["name"]["raw"]) for ref in visible)


def test_self_dependencies_are_marked() -> None:
    project = _project("zod")
    plan = plan_project(project)
    assert plan.success
    for artifact in plan.artifacts:
        if not artifact.workspace_path.endswith(".schema.ts"):
            continue
        context = _context(project, plan, artifact, "file.dependencies[].is_self")
        for item in context["file"]["dependencies"]:
            assert item["is_self"] is False or artifact.identity in {
                dependency.producer_file for dependency in artifact.generated_dependencies
            }


def test_ambiguous_slot_lookup_is_an_explicit_error(monkeypatch: pytest.MonkeyPatch) -> None:
    project, plan, controller = _nest()
    duplicated = next(
        item for item in controller.generated_dependencies if item.slot == "schema.validation"
    )
    twin = type(duplicated)(
        consumer=duplicated.consumer,
        producer=type(duplicated.producer)(
            pack=duplicated.producer.pack,
            template="other",
            subject=duplicated.producer.subject,
        ),
        producer_file=duplicated.producer_file,
        producer_path=duplicated.producer_path,
        producer_symbols=duplicated.producer_symbols,
        slot=duplicated.slot,
    )
    object.__setattr__(
        controller, "generated_dependencies", (*controller.generated_dependencies, twin)
    )
    with pytest.raises(ContextProjectionError, match="representation"):
        _context(
            project,
            plan,
            controller,
            "operations[].input.value.generated.schema_validation.symbol",
        )
