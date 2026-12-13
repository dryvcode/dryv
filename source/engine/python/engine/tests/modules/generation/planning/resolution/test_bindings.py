from __future__ import annotations

from typing import Any, cast

import pytest
import yaml
from pydantic import ValidationError

from dryv.engine.contracts.engine import EngineProject, TextFile
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.context.projection.session_error import ContextProjectionError
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from tests.modules.generation.planning.support import project_from_documents

_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
groups:
  core: {}
schemas:
  core.User:
    group:
      $ref: '#/groups/core'
operations:
  core.CreateUser:
    group:
      $ref: '#/groups/core'
    input:
      fields:
        - name: user
          value:
            $ref: '#/schemas/core.User'
"""

_PROVIDER = """version: dryv.pack/v1alpha1
key: demo.validation
source: templates
info: { title: Validation, version: "1" }
selections:
  schemas: { subject: schema, scope: each }
templates:
  dto:
    $ref: '#/selections/schemas'
    output:
      name: $(subject.name.kebab)
      symbol: $(subject.name.pascal)Dto
provides:
  schema.validation:
    $ref: '#/templates/dto'
"""

_CONSUMER = """version: dryv.pack/v1alpha1
key: demo.server
source: templates
info: { title: Server, version: "1" }
selections:
  operations: { subject: operation, scope: each }
templates:
  handler:
    $ref: '#/selections/operations'
    output:
      name: $(subject.name.kebab)
    imports:
      - $ref: '#/needs/schema.validation'
needs:
  schema.validation: required
"""

_RESOURCES = (
    TextFile(path="packs/validation/templates/{dto}/$(name).dto.ts", content="dto"),
    TextFile(path="packs/server/templates/{handler}/$(name).handler.ts", content="handler"),
)


def _plan_codes(
    manifests: dict[str, str],
    bindings: dict[str, dict[str, str]] | None = None,
) -> list[str]:
    plan = plan_project(
        project_from_documents(ir=_IR, manifests=manifests, resources=_RESOURCES, bindings=bindings)
    )
    return [item.code for item in plan.diagnostics if item.severity == "error"]


def test_bound_need_plans_cleanly() -> None:
    assert (
        _plan_codes(
            {"validation": _PROVIDER, "server": _CONSUMER},
            {"server": {"schema.validation": "validation"}},
        )
        == []
    )


def test_required_need_must_be_bound() -> None:
    assert _plan_codes({"validation": _PROVIDER, "server": _CONSUMER}) == ["usage.bind.missing"]


@pytest.mark.parametrize("strength", ["recommended", "optional"])
def test_non_required_needs_may_remain_unbound(strength: str) -> None:
    consumer = _CONSUMER.replace("schema.validation: required", f"schema.validation: {strength}")
    assert _plan_codes({"validation": _PROVIDER, "server": consumer}) == []


def test_binding_must_name_an_enabled_pack() -> None:
    assert _plan_codes({"server": _CONSUMER}, {"server": {"schema.validation": "validation"}}) == [
        "usage.bind.unknown_pack"
    ]


def test_bound_pack_must_provide_the_slot() -> None:
    other = _CONSUMER.replace("key: demo.server", "key: demo.other").replace(
        "needs:\n  schema.validation: required\n",
        "needs:\n  schema.validation: optional\n",
    )
    assert _plan_codes(
        {"other": other, "server": _CONSUMER}, {"server": {"schema.validation": "other"}}
    ) == ["usage.bind.slot_not_provided"]


def test_binding_a_slot_the_pack_does_not_need_is_rejected() -> None:
    assert _plan_codes(
        {"validation": _PROVIDER}, {"validation": {"schema.types": "validation"}}
    ) == ["usage.bind.unexpected"]


def test_imports_may_only_use_declared_needs() -> None:
    without_needs = _CONSUMER.split("needs:\n")[0]
    with pytest.raises(ValidationError, match="doesn't declare that need"):
        DryvPack.model_validate(yaml.safe_load(without_needs))


def test_provider_template_must_select_the_slot_subject() -> None:
    wrong = _PROVIDER.replace("schema.validation:", "operation.client:")
    with pytest.raises(ValidationError, match="subject_mismatch"):
        DryvPack.model_validate(yaml.safe_load(wrong))


def test_operation_server_need_uses_the_same_slot_compatibility_system() -> None:
    provider = """version: dryv.pack/v1alpha1
key: demo.operation.server
source: templates
info: { title: Operation server, version: "1" }
selections:
  operations: { subject: operation, scope: each }
templates:
  handler:
    $ref: '#/selections/operations'
    output:
      name: $(subject.name.kebab)
      symbol: $(subject.name.pascal)Handler
provides:
  operation.server:
    $ref: '#/templates/handler'
"""
    consumer = _CONSUMER.replace("schema.validation", "operation.server")
    resources = (
        TextFile(path="packs/validation/templates/{handler}/$(name).handler.ts", content="h"),
        TextFile(path="packs/server/templates/{handler}/$(name).controller.ts", content="c"),
    )
    plan = plan_project(
        project_from_documents(
            ir=_IR,
            manifests={"validation": provider, "server": consumer},
            resources=resources,
            bindings={"server": {"operation.server": "validation"}},
        )
    )

    assert plan.success, [item.message for item in plan.diagnostics]
    handler = next(item for item in plan.artifacts if item.pack == "server")
    [edge] = handler.generated_dependencies
    assert edge.slot == "operation.server"
    assert edge.producer.pack == "validation"


def test_unknown_slots_are_rejected() -> None:
    wrong = _PROVIDER.replace("schema.validation:", "schema.magic:")
    with pytest.raises(ValidationError):
        DryvPack.model_validate(yaml.safe_load(wrong))


def test_packs_cannot_bind_each_other_in_a_cycle() -> None:
    types_pack = (
        _PROVIDER.replace("key: demo.validation", "key: demo.types")
        .replace("schema.validation:\n    $ref", "schema.types:\n    $ref")
        .replace("{dto}", "{dto}")
        + "needs:\n  schema.validation: required\n"
    )
    validation_pack = _PROVIDER + "needs:\n  schema.types: required\n"
    resources = (
        TextFile(path="packs/types/templates/{dto}/$(name).types.ts", content="t"),
        TextFile(path="packs/validation/templates/{dto}/$(name).dto.ts", content="v"),
    )
    plan = plan_project(
        project_from_documents(
            ir=_IR,
            manifests={"types": types_pack, "validation": validation_pack},
            resources=resources,
            bindings={
                "types": {"schema.validation": "validation"},
                "validation": {"schema.types": "types"},
            },
        )
    )
    assert [item.code for item in plan.diagnostics] == ["planner.bind.cycle"]


def test_a_pack_cannot_fill_its_own_need() -> None:
    assert _plan_codes({"server": _CONSUMER}, {"server": {"schema.validation": "server"}}) == [
        "usage.bind.self"
    ]


def _cross_pack_project(provider: str = _PROVIDER) -> EngineProject:
    return project_from_documents(
        ir=_IR,
        manifests={"validation": provider, "server": _CONSUMER},
        resources=_RESOURCES,
        destinations={"dto": "src/dto", "server": "src/server"},
        pack_destinations={"validation": ("dto",), "server": ("server",)},
        pack_destination_roots={"validation": ("contracts",), "server": ("modules",)},
        bindings={"server": {"schema.validation": "validation"}},
    )


def test_needs_resolve_to_the_bound_providers_files_across_destinations() -> None:
    project = _cross_pack_project()
    plan = plan_project(project)
    assert plan.success, [item.message for item in plan.diagnostics]

    handler = next(item for item in plan.artifacts if item.template_key == "handler")
    [edge] = handler.generated_dependencies
    assert edge.slot == "schema.validation"
    assert edge.producer.pack == "validation"
    assert edge.producer_path == "src/dto/contracts/user.dto.ts"

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        handler,
        validate_requirements(
            ContextRequirementSet(
                exact=(
                    ExactContextRequirement(path="file.dependencies[].pack"),
                    ExactContextRequirement(path="file.dependencies[].path.relative"),
                    ExactContextRequirement(path="file.dependencies[].slot"),
                    ExactContextRequirement(path="file.dependencies[].symbol"),
                )
            ),
            InvocationEnvelope(subject="operation", scope="each"),
        ),
    )
    assert cast(dict[str, Any], context.root)["file"]["dependencies"] == [
        {
            "pack": "demo.validation",
            "path": {"relative": "../../dto/contracts/user.dto.ts"},
            "slot": "schema.validation",
            "symbol": "UserDto",
        }
    ]


def test_destination_import_addressing_uses_final_rooted_provider_path() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"validation": _PROVIDER, "server": _CONSUMER},
        resources=_RESOURCES,
        destinations={"backend": "apps/backend"},
        destination_imports={"backend": ("src", "@/")},
        pack_destinations={"validation": ("backend",), "server": ("backend",)},
        pack_destination_roots={"validation": ("src", "contracts"), "server": ("src", "modules")},
        bindings={"server": {"schema.validation": "validation"}},
    )
    plan = plan_project(project)
    assert plan.success, [item.message for item in plan.diagnostics]
    handler = next(item for item in plan.artifacts if item.template_key == "handler")

    context = DemandDrivenContextProjector().project(
        project,
        plan,
        handler,
        validate_requirements(
            ContextRequirementSet(
                exact=(
                    ExactContextRequirement(path="file.dependencies[].path.import_root"),
                    ExactContextRequirement(path="file.dependencies[].path.prefixed"),
                    ExactContextRequirement(path="file.dependencies[].path.relative"),
                )
            ),
            InvocationEnvelope(subject="operation", scope="each"),
        ),
    )

    assert cast(dict[str, Any], context.root)["file"]["dependencies"] == [
        {
            "path": {
                "import_root": "contracts/user.dto.ts",
                "prefixed": "@/contracts/user.dto.ts",
                "relative": "../contracts/user.dto.ts",
            }
        }
    ]


def test_destination_import_addressing_fails_when_provider_is_outside_root() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"validation": _PROVIDER, "server": _CONSUMER},
        resources=_RESOURCES,
        destinations={"backend": "apps/backend"},
        destination_imports={"backend": ("src", "@/")},
        pack_destinations={"validation": ("backend",), "server": ("backend",)},
        pack_destination_roots={"validation": ("generated",), "server": ("src", "modules")},
        bindings={"server": {"schema.validation": "validation"}},
    )
    plan = plan_project(project)
    assert plan.success, [item.message for item in plan.diagnostics]
    handler = next(item for item in plan.artifacts if item.template_key == "handler")

    with pytest.raises(ContextProjectionError, match="outside destination import root"):
        DemandDrivenContextProjector().project(
            project,
            plan,
            handler,
            validate_requirements(
                ContextRequirementSet(
                    exact=(ExactContextRequirement(path="file.dependencies[].path.import_root"),)
                ),
                InvocationEnvelope(subject="operation", scope="each"),
            ),
        )


def test_referenced_subjects_the_provider_does_not_generate_fail_planning() -> None:
    narrow = _PROVIDER.replace(
        "schemas: { subject: schema, scope: each }",
        "schemas: { subject: schema, scope: each, filter: { all: { role: entity } } }",
    )
    plan = plan_project(_cross_pack_project(narrow))
    assert [item.code for item in plan.diagnostics] == ["planner.bind.uncovered_subject"]


def test_public_plan_names_the_provider_and_slot() -> None:
    plan = plan_project(_cross_pack_project())
    handler = next(item for item in plan.artifacts if item.template_key == "handler")
    [dependency] = handler.to_public().dependencies
    assert (dependency.pack, dependency.slot, dependency.path) == (
        "validation",
        "schema.validation",
        "src/dto/contracts/user.dto.ts",
    )


_SHARING = """needs:
  schema.validation: optional
"""


def test_a_pack_that_also_provides_a_needed_slot_keeps_what_the_bound_pack_lacks() -> None:
    consumer = (
        _PROVIDER.replace("key: demo.validation", "key: demo.server").replace(
            "      symbol: $(subject.name.pascal)Dto\n",
            "      symbol: $(subject.name.pascal)Dto\n"
            "    imports:\n      - $ref: '#/needs/schema.validation'\n",
        )
        + _SHARING
    )
    narrow = _PROVIDER.replace(
        "schemas: { subject: schema, scope: each }",
        "schemas: { subject: schema, scope: each, filter: { all: { role: entity } } }",
    )
    resources = (
        TextFile(path="packs/validation/templates/{dto}/$(name).dto.ts", content="v"),
        TextFile(path="packs/server/templates/{dto}/$(name).own.ts", content="o"),
    )
    for provider, shared in ((_PROVIDER, 1), (narrow, 0)):
        plan = plan_project(
            project_from_documents(
                ir=_IR,
                manifests={"validation": provider, "server": consumer},
                resources=resources,
                bindings={"server": {"schema.validation": "validation"}},
            )
        )
        assert plan.success, [item.message for item in plan.diagnostics]
        own = next(item for item in plan.artifacts if item.pack == "server")
        assert len(own.generated_dependencies) == shared


def test_a_pack_cannot_require_a_slot_it_provides() -> None:
    with pytest.raises(ValidationError, match="only as optional"):
        DryvPack.model_validate(
            yaml.safe_load(_PROVIDER + "needs:\n  schema.validation: required\n")
        )
