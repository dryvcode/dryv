"""What a pack reads about the `rpc` facet: selection by `facet: rpc` and the method on the operation context."""

from __future__ import annotations

from typing import Any, cast

from dryv.engine.contracts.engine import EngineProject, TextFile
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario
from tests.modules.generation.planning.support import project_from_documents
from tests.support.paths import FIXTURES_ROOT

_PACK = """\
version: dryv.pack/v1alpha1
key: rpc.pack
source: templates
info:
  title: Rpc
  version: "1"
selections:
  rpc-operations:
    subject: operation
    filter:
      all: { facet: rpc }
    scope: each
templates:
  method:
    $ref: '#/selections/rpc-operations'
"""


def _project() -> EngineProject:
    return project_from_documents(
        ir=load_canonical_ir_scenario("complete").content,
        manifests={"rpc": _PACK},
        resources=(
            TextFile(path="packs/rpc/templates/{method}/$(subject.name.kebab).txt", content="m"),
        ),
    )


def test_a_pack_selects_operations_by_the_rpc_facet_and_reads_the_method() -> None:
    project = _project()
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifacts = [item for item in plan.artifacts if item.template_key == "method"]
    assert sorted(item.workspace_path.rsplit("/", 1)[-1] for item in artifacts) == [
        "create-user.txt",
        "get-user.txt",
    ]

    methods: dict[str, str] = {}
    for artifact in artifacts:
        context = DemandDrivenContextProjector().project(
            project,
            plan,
            artifact,
            validate_requirements(
                ContextRequirementSet(
                    exact=(ExactContextRequirement(path="operation.facets.rpc.method"),)
                ),
                InvocationEnvelope(subject=cast(Any, "operation"), scope="each"),
            ),
        )
        operation = cast(dict[str, Any], context.root)["operation"]
        methods[artifact.workspace_path.rsplit("/", 1)[-1]] = operation["facets"]["rpc"]["method"]
    # CreateUser names its method; GetUser takes the default `<feature>.<operation>`.
    assert methods == {"create-user.txt": "users.create", "get-user.txt": "UserManagement.GetUser"}


def test_an_rpc_operation_exposes_its_emitted_events_with_their_payloads() -> None:
    project = _project()
    plan = plan_project(project)
    artifact = next(
        item for item in plan.artifacts if item.workspace_path.endswith("create-user.txt")
    )
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(
                exact=tuple(
                    ExactContextRequirement(path=p)
                    for p in (
                        "operation.emissions[].event.name.raw",
                        "operation.emissions[].payload.kind",
                        "operation.emissions[].payload.schema.name.raw",
                    )
                )
            ),
            InvocationEnvelope(subject=cast(Any, "operation"), scope="each"),
        ),
    )
    emissions = cast(dict[str, Any], context.root)["operation"]["emissions"]
    assert [item["event"]["name"]["raw"] for item in emissions] == ["UserCreated"]
    assert emissions[0]["payload"]["kind"] == "schema"
    assert emissions[0]["payload"]["schema"]["name"]["raw"] == "UserProfile"


def test_the_rpc_daemon_example_plans_one_file_per_rpc_operation() -> None:
    root = FIXTURES_ROOT / "projects" / "rpc-daemon"
    project = project_from_documents(
        ir=(root / "dryv.ir.yaml").read_text(),
        manifests={"rpc-methods": (root / "packs/rpc-methods/dryv.pack.yaml").read_text()},
        resources=(
            TextFile(
                path="packs/rpc-methods/templates/{method}/$(subject.name.kebab).txt.j2",
                content="m",
            ),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    assert sorted(item.workspace_path.rsplit("/", 1)[-1] for item in plan.artifacts) == [
        "get-file.txt",
        "touch-file.txt",
    ]
