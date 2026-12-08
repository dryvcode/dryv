import json

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements


def project(*apps: str, dependencies: bool = False) -> EngineProject:
    operation = {"$ref": "#/operations/domain.CreateOrder"}
    ir = {
        "version": "dryv.ir/v1alpha1",
        "key": "shop",
        "info": {"title": "Shop", "version": "1"},
        "groups": {"domain": {}},
        "operations": {"domain.CreateOrder": {"group": {"$ref": "#/groups/domain"}}},
        "applications": {
            "database": {"groups": [{"$ref": "#/groups/domain"}], "provides": [operation]},
            "api": {
                "groups": [{"$ref": "#/groups/domain"}],
                "provides": [operation],
                "consumes": [
                    {"application": {"$ref": "#/applications/database"}, "operation": operation}
                ],
            },
            "web": {
                "groups": [{"$ref": "#/groups/domain"}],
                "consumes": [
                    {"application": {"$ref": "#/applications/api"}, "operation": operation}
                ],
            },
        },
    }
    usage = {
        "version": "dryv/v1alpha1",
        "sources": {
            "authoring": {"main": {"type": "ir", "path": "main.ir.json"}},
            "packs": {"local": {"path": "packs"}},
        },
        "authoring": {"source": {"$ref": "#/sources/authoring/main"}},
        "destinations": {name: {"path": f"src/{name}"} for name in ["api", "database", "web"]},
        "packs": {
            name: {
                "source": {"$ref": "#/sources/packs/local", "path": "."},
                "destination": {"$ref": f"#/destinations/{name}"},
                "operations": "consumed" if name == "web" else "provided",
            }
            for name in ["api", "database", "web"]
        },
        "applications": {
            name: {
                "authoring": {"$ref": "#/sources/authoring/main"},
                "application": {"$ref": f"#/applications/{name}"},
                "packs": [{"$ref": f"#/packs/{name}"}],
            }
            for name in ["api", "database", "web"]
        },
        "build": {"selection": {"apps": list(apps), "with_dependencies": dependencies}},
    }
    pack = {
        "version": "dryv.pack/v1alpha1",
        "key": "test",
        "info": {"title": "Test", "version": "1"},
        "source": "templates",
        "selections": {"operations": {"subject": "operation", "scope": "each"}},
        "templates": {"operation": {"$ref": "#/selections/operations"}},
    }
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(path="dryv.yaml", content=json.dumps(usage)),
                TextFile(path="main.ir.json", content=json.dumps(ir)),
                TextFile(path="packs/dryv.pack.yaml", content=json.dumps(pack)),
                TextFile(
                    path="packs/templates/{operation}/$(subject.name.kebab).ts",
                    content="{{ application.name.raw }}",
                ),
            ]
        )
    )


def test_api_only_writes_api_but_dependency_closure_is_explicit() -> None:
    plan = plan_project(project("api"))
    assert plan.success, plan.diagnostics
    assert {artifact.pack for artifact in plan.artifacts} == {"api"}
    expanded = plan_project(project("api", dependencies=True))
    assert expanded.success, expanded.diagnostics
    assert {artifact.pack for artifact in expanded.artifacts} == {"api", "database"}


def test_active_application_context_resolves_in_multi_app_ir() -> None:
    source = project("web")
    plan = plan_project(source)
    assert plan.success, plan.diagnostics
    assert {artifact.pack for artifact in plan.artifacts} == {"web"}
    artifact = plan.artifacts[0]
    context = DemandDrivenContextProjector().project(
        source,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(
                exact=(
                    ExactContextRequirement(path="application.consumes[].application.id"),
                    ExactContextRequirement(path="application.name.raw"),
                )
            ),
            InvocationEnvelope(subject="operation", scope="each"),
        ),
    )
    assert context.root["application"] == {
        "name": {"raw": "web"},
        "consumes": [{"application": {"id": "#/applications/api"}}],
    }


def test_unknown_app_selection_fails_before_planning_outputs() -> None:
    plan = plan_project(project("missing"))
    assert not plan.success
    assert not plan.artifacts
    assert plan.diagnostics[0].code == "usage.selection.invalid"
