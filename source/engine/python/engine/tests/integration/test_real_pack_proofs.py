from __future__ import annotations

from typing import Any, cast

import pytest

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualFile, VirtualWorkspace
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from tests.support.paths import FIXTURES_ROOT, REPOSITORY_ROOT

_IR = FIXTURES_ROOT / "ir" / "flagship.ir.yaml"
_PACKS = FIXTURES_ROOT / "packs"


# Packs that need slots are planned with the providers they bind (decision 0014).
_COMPANIONS: dict[str, dict[str, str]] = {
    "nestjs": {
        "schema.validation": "class-validator",
        "schema.persistence": "typeorm",
    },
}


def _pack_files(pack_name: str) -> list[VirtualFile]:
    pack_root = _PACKS / pack_name
    if not pack_root.exists():
        pack_root = REPOSITORY_ROOT / "examples/packs" / pack_name
    files: list[VirtualFile] = []
    for source in sorted(pack_root.rglob("*")):
        relative_path = source.relative_to(pack_root)
        if not source.is_file() or source.name == "dryv.yaml" or relative_path.parts[0] == "tests":
            continue
        relative = relative_path.as_posix()
        files.append(
            TextFile(
                path=f"packs/{pack_name}/{relative}",
                content=source.read_text(encoding="utf-8"),
            )
        )
    return files


def _project(pack_name: str) -> EngineProject:
    companions = _COMPANIONS.get(pack_name, {})
    usage = [
        "version: dryv/v1alpha1",
        "sources:",
        "  authoring:",
        "    ir: { type: ir, path: dryv.ir.yaml }",
        "  packs:",
        "    local: { path: packs }",
        "destinations:",
        "  proof: { path: proof }",
        *(f"  {provider}: {{ path: {provider} }}" for provider in sorted(set(companions.values()))),
        "authoring:",
        "  source: { $ref: '#/sources/authoring/ir' }",
        "packs:",
        "  proof:",
        f"    source: {{ $ref: '#/sources/packs/local', path: {pack_name} }}",
        "    destination: { $ref: '#/destinations/proof' }",
    ]
    if companions:
        usage.append("    bind:")
        usage.extend(
            f"      {slot}: {{ $ref: '#/packs/{provider}' }}"
            for slot, provider in sorted(companions.items())
        )
    for provider in sorted(set(companions.values())):
        usage.extend(
            (
                f"  {provider}:",
                f"    source: {{ $ref: '#/sources/packs/local', path: {provider} }}",
                f"    destination: {{ $ref: '#/destinations/{provider}' }}",
            )
        )
    files: list[VirtualFile] = [
        TextFile(path="dryv.yaml", content="\n".join((*usage, ""))),
        TextFile(path="dryv.ir.yaml", content=_IR.read_text(encoding="utf-8")),
        *_pack_files(pack_name),
    ]
    for provider in sorted(set(companions.values())):
        files.extend(_pack_files(provider))
    return EngineProject(workspace=VirtualWorkspace(files=files))


def _own(plan_artifacts: tuple[Any, ...]) -> list[Any]:
    """Artifacts of the pack under test, not of its companions."""

    return [item for item in plan_artifacts if item.workspace_path.startswith("proof/")]


@pytest.mark.parametrize(
    ("pack_name", "renderers"),
    [
        ("nestjs", {"handlebars": ".hbs", "jinja": ".j2"}),
        ("fastapi-backend", {"jinja": ".j2"}),
        ("dart-client-sdk", {"jinja": ".j2"}),
        ("typeorm", {"jinja": ".j2"}),
        ("class-validator", {"jinja": ".j2"}),
        ("zod", {"handlebars": ".hbs"}),
        ("joi", {"jinja": ".j2"}),
    ],
)
def test_real_pack_plans_are_deterministic_and_executable(
    pack_name: str,
    renderers: dict[str, str],
) -> None:
    project = _project(pack_name)
    first = plan_project(project)
    second = plan_project(project)

    assert first.success, [item.message for item in first.diagnostics]
    assert first.public_artifacts() == second.public_artifacts()
    assert first.artifacts
    rendered = [item for item in _own(first.artifacts) if item.mode == "rendered"]
    assert rendered
    assert {item.renderer for item in rendered} == set(renderers)
    assert all(
        item.renderer is not None and item.source_path.endswith(renderers[item.renderer])
        for item in rendered
    )
    assert all(item.workspace_path for item in rendered)
    assert any(item.symbols for item in rendered)
    assert all(
        next(
            file.content
            for file in project.workspace.files
            if isinstance(file, TextFile) and file.path == item.source_path
        ).strip()
        for item in rendered
    )

    if pack_name == "fastapi-backend":
        paths = {item.workspace_path.removeprefix("proof/") for item in first.artifacts}
        # A library, not an app: models, routers and a package index at the destination root.
        assert {
            "__init__.py",
            "models/__init__.py",
            "models/page.py",
            "models/user_page.py",
            "models/user_profile.py",
            "routers/__init__.py",
            "routers/core_user_management.py",
        } <= paths
        assert not any(path.startswith(("app/", "tests/")) for path in paths)


def test_nestjs_pack_imports_bound_validation_and_persistence() -> None:
    plan = plan_project(_project("nestjs"))
    assert plan.success, [item.message for item in plan.diagnostics]
    controller = next(
        item for item in plan.artifacts if item.workspace_path.endswith(".controller.ts")
    )
    # Only features with HTTP operations get a controller, nested by group and feature.
    assert (
        controller.workspace_path == "proof/src/core/user-management/user-management.controller.ts"
    )
    slots = {(edge.slot, edge.producer.pack) for edge in controller.generated_dependencies}
    assert slots == {
        ("schema.validation", "class-validator"),
        ("schema.persistence", "typeorm"),
    }


def test_dart_pack_generates_clients_only_for_http_operations() -> None:
    plan = plan_project(_project("dart-client-sdk"))
    assert plan.success, [item.message for item in plan.diagnostics]
    paths = {item.workspace_path.removeprefix("proof/") for item in plan.artifacts}

    assert "lib/src/core/user_management/user_management_api.dart" in paths
    assert not any("user_administration_api" in path for path in paths)
    assert {"lib/src/transport.dart", "pubspec.yaml"} <= paths


def test_schema_invariants_project_into_template_context() -> None:
    project = _project("fastapi-backend")
    plan = plan_project(project)
    assert plan.success, [item.message for item in plan.diagnostics]

    def invariants_for(path: str) -> object:
        artifact = next(item for item in plan.artifacts if item.workspace_path == f"proof/{path}")
        context = DemandDrivenContextProjector().project(
            project,
            plan,
            artifact,
            validate_requirements(
                ContextRequirementSet(
                    exact=tuple(
                        ExactContextRequirement(path=path)
                        for path in sorted(
                            (
                                "schema.invariants[].form.kind",
                                "schema.invariants[].form.comparisons[].left.field.snake",
                                "schema.invariants[].form.comparisons[].operator",
                                "schema.invariants[].form.comparisons[].right.field.snake",
                                "schema.invariants[].message",
                                "schema.invariants[].name.raw",
                                "schema.invariants[].rule.name.raw",
                            )
                        )
                    )
                ),
                InvocationEnvelope(subject="schema", scope="each"),
            ),
        )
        return cast(dict[str, Any], context.root)["schema"]["invariants"]

    assert invariants_for("models/user_profile.py") == [
        {
            "name": {"raw": "externalIdIsDistinct"},
            "message": "The external customer ID must differ from the user ID.",
            "rule": {"name": {"raw": "ExternalIdIsDistinct"}},
            "form": {
                "kind": "comparison",
                "comparisons": [
                    {
                        "left": {"field": {"snake": "external_customer_id"}},
                        "operator": "not-equal",
                        "right": {"field": {"snake": "id"}},
                    }
                ],
            },
        }
    ]
    # The request projection leaves out `id`, so the rule doesn't carry over.
    assert invariants_for("models/create_user_request.py") == []
