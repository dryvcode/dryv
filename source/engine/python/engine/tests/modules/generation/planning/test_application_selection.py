import json
from typing import Any

import pytest
import yaml

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.planning.selection.applications import scope_indexes
from dryv.engine.modules.generation.planning.selection.index import build_semantic_indexes
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario


def project(*apps: str, dependencies: bool = False, relay: bool | None = None) -> EngineProject:
    operation = {"$ref": "#/operations/domain.CreateOrder"}
    ir: dict[str, Any] = {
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
    pack: dict[str, Any] = {
        "version": "dryv.pack/v1alpha1",
        "key": "test",
        "info": {"title": "Test", "version": "1"},
        "source": "templates",
        "selections": {"operations": {"subject": "operation", "scope": "each"}},
        "templates": {"operation": {"$ref": "#/selections/operations"}},
    }
    if relay is not None:
        ir["policies"] = {
            "Permit": {
                "group": {"$ref": "#/groups/domain"},
                "role": "authorization",
                "custom": True,
            }
        }
        api = ir["applications"]["api"]
        del api["provides"]
        (binding,) = api.pop("consumes")
        api["relays"] = [{**binding, "policies": [{"$ref": "#/policies/Permit"}]}]
        if relay:
            pack["capabilities"] = {"security": ["relay"]}
            if "web" not in apps:
                pack["selections"]["operations"]["filter"] = {"all": {"relayed": True}}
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


def test_only_a_capable_pack_receives_the_relay_with_its_permission() -> None:
    source = project("api", relay=True)
    plan = plan_project(source)
    assert plan.success, plan.diagnostics
    context = DemandDrivenContextProjector().project(
        source,
        plan,
        plan.artifacts[0],
        validate_requirements(
            ContextRequirementSet(
                exact=tuple(
                    ExactContextRequirement(path=item)
                    for item in (
                        "application.relays[].operation.id",
                        "operation.relay.application.id",
                        "operation.relay.policies[].id",
                    )
                )
            ),
            InvocationEnvelope(subject="operation", scope="each"),
        ),
    )
    assert context.root["operation"] == {
        "relay": {
            "application": {"id": "#/applications/database"},
            "policies": [{"id": "#/policies/Permit"}],
        }
    }
    assert context.root["application"] == {
        "relays": [{"operation": {"id": "#/operations/domain.CreateOrder"}}]
    }
    unsupported = plan_project(project("api", relay=False))
    assert unsupported.success, unsupported.diagnostics
    assert not unsupported.artifacts
    assert any(
        d.code == "planner.pack.security_unhandled" and "relay" in d.message
        for d in unsupported.diagnostics
    )
    expanded = plan_project(project("web", dependencies=True, relay=True))
    assert {item.pack for item in expanded.artifacts} == {"api", "database", "web"}


@pytest.mark.parametrize(
    "defect", ["unknown", "wrong-operation", "self", "duplicate", "no-permission", "unknown-policy"]
)
def test_relay_cannot_change_its_provider_or_drop_permission(defect: str) -> None:
    raw = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    relay = raw["applications"]["AdminConsole"]["relays"][0]
    if defect == "unknown":
        relay["application"]["$ref"] = "#/applications/Unknown"
    elif defect == "wrong-operation":
        relay["operation"]["$ref"] = "#/operations/ListUsers"
    elif defect == "self":
        relay["application"]["$ref"] = "#/applications/AdminConsole"
    elif defect == "duplicate":
        raw["applications"]["AdminConsole"]["relays"].append(relay)
    elif defect == "no-permission":
        relay["policies"] = [{"$ref": "#/policies/core.Authenticated"}]
    else:
        relay["policies"].append({"$ref": "#/policies/Unknown"})
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    assert any(item.code.startswith("ir.application.relay_") for item in result.diagnostics)


def test_relay_includes_provider_wire_types_but_not_its_private_operations_or_schemas() -> None:
    raw = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    raw["groups"]["edge"] = {}
    raw["applications"]["Gateway"] = {
        "groups": [{"$ref": "#/groups/edge"}],
        "relays": raw["applications"]["AdminConsole"]["relays"],
    }
    ir = DryvIR.model_validate(raw)
    gateway = scope_indexes(
        build_semantic_indexes(ir), "Gateway", "provided", set(), relay_capable=True
    )
    refs = {item.identity.ref for item in gateway.selection.subjects}
    assert {
        "#/operations/CreateUser",
        "#/schemas/CreateUserRequest",
        "#/schemas/UserProfile",
        "#/properties/primitives/UserId",
        "#/failures/UserNotFound",
    } <= refs
    assert {"#/operations/ListUsers", "#/schemas/UserEnvelope", "#/events/UserCreated"}.isdisjoint(
        refs
    )


def narrowed(select: dict[str, str], word: str = "select") -> EngineProject:
    source = project("api")
    files = {item.path: item for item in source.workspace.files}
    ir = json.loads(files["main.ir.json"].content)
    ir["groups"]["audit"] = {}
    ir["operations"]["audit.Record"] = {"group": {"$ref": "#/groups/audit"}}
    ir["applications"]["api"]["groups"].append({"$ref": "#/groups/audit"})
    ir["applications"]["api"]["provides"].append({"$ref": "#/operations/audit.Record"})
    usage = json.loads(files["dryv.yaml"].content)
    usage["packs"]["api"][word] = select
    changed = {
        "main.ir.json": json.dumps(ir),
        "dryv.yaml": json.dumps(usage),
    }
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(path=path, content=changed.get(path, str(item.content)))
                for path, item in files.items()
            ]
        )
    )


def test_select_keeps_only_the_named_group_of_the_application() -> None:
    plan = plan_project(narrowed({"group": "audit"}))
    assert plan.success, plan.diagnostics
    assert [artifact.workspace_path.rsplit("/", 1)[-1] for artifact in plan.artifacts] == [
        "record.ts"
    ]


def test_select_that_matches_nothing_names_the_activation() -> None:
    plan = plan_project(narrowed({"role": "config"}))
    assert not plan.success
    assert [item.code for item in plan.diagnostics] == ["usage.select.empty"]
    assert "'api'" in plan.diagnostics[0].message


def test_exclude_removes_the_named_group_of_the_application() -> None:
    plan = plan_project(narrowed({"group": "audit"}, "exclude"))
    assert plan.success, plan.diagnostics
    names = [artifact.workspace_path.rsplit("/", 1)[-1] for artifact in plan.artifacts]
    assert names == ["create-order.ts"]


def test_exclude_that_matches_nothing_names_the_activation() -> None:
    plan = plan_project(narrowed({"group": "audti"}, "exclude"))
    assert [item.code for item in plan.diagnostics] == ["usage.exclude.empty"]
    assert "'api'" in plan.diagnostics[0].message


def test_an_application_gets_a_value_or_base_only_when_something_it_has_uses_it() -> None:
    value = {"kind": "text", "group": {"$ref": "#/groups/shared"}, "type": "string"}
    ir = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "shop",
            "info": {"title": "Shop", "version": "1"},
            "groups": {"shared": {}},
            "properties": {
                "primitives": {f"shared.{name}": value for name in ("Used", "Inherited", "Unused")}
            },
            "schemas": {
                "shared.Base": {
                    "group": {"$ref": "#/groups/shared"},
                    "abstract": True,
                    "fields": {
                        "a": {
                            "kind": "property",
                            "$ref": "#/properties/primitives/shared.Inherited",
                        }
                    },
                },
                "shared.UnusedBase": {
                    "group": {"$ref": "#/groups/shared"},
                    "abstract": True,
                    "fields": {
                        "a": {"kind": "property", "$ref": "#/properties/primitives/shared.Unused"}
                    },
                },
                "shared.Order": {
                    "group": {"$ref": "#/groups/shared"},
                    "extends": {"$ref": "#/schemas/shared.Base"},
                    "fields": {
                        "b": {"kind": "property", "$ref": "#/properties/primitives/shared.Used"}
                    },
                },
            },
            "applications": {"api": {"groups": [{"$ref": "#/groups/shared"}]}},
        }
    )
    scoped = scope_indexes(build_semantic_indexes(ir), "api", "provided", set())
    names = {item.identity.ref.rsplit("/", 1)[-1] for item in scoped.selection.subjects}
    assert {"shared.Order", "shared.Base", "shared.Used", "shared.Inherited"} <= names
    assert not {"shared.Unused", "shared.UnusedBase"} & names
