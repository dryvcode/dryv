"""An application-dependent path with several applications says which applications and how to choose."""

from __future__ import annotations

from typing import Any, cast

import pytest
import yaml

from dryv.engine.contracts.engine import TextFile
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.modules.generation.context.projection import (
    ContextProjectionError,
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario
from tests.modules.generation.planning.support import project_from_documents

_PACK = """\
version: dryv.pack/v1alpha1
key: routes.pack
source: templates
info: {title: Routes, version: "1"}
selections:
  routes:
    subject: operation
    filter:
      all: { facet: http }
    scope: each
templates:
  route: {$ref: '#/selections/routes'}
"""


def test_the_error_names_the_pack_the_applications_and_the_remedy() -> None:
    ir = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    ir["applications"]["MobileApp"] = {"description": "A second application"}
    project = project_from_documents(
        ir=yaml.safe_dump(ir),
        manifests={"routes": _PACK},
        resources=(
            TextFile(path="packs/routes/templates/{route}/$(subject.name.kebab).txt", content="r"),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = next(item for item in plan.artifacts if item.template_key == "route")
    requirements = ContextRequirementSet(
        exact=(ExactContextRequirement(path="operation.facets.http.path.effective"),)
    )
    with pytest.raises(ContextProjectionError) as raised:
        DemandDrivenContextProjector().project(
            project,
            plan,
            artifact,
            validate_requirements(
                requirements, InvocationEnvelope(subject=cast(Any, "operation"), scope="each")
            ),
        )
    message = str(raised.value)
    assert raised.value.code == "context.projection.application_ambiguous"
    assert "AdminConsole" in message and "MobileApp" in message and "routes" in message
    assert "applications.<name>.packs" in message
