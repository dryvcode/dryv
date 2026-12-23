from __future__ import annotations

from typing import get_args

from dryv.engine.contracts.engine import TextFile
from dryv.engine.contracts.generation.packs.document import SecurityRule
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.planning.resolution.security import (
    APPLICATION_RULES,
    EVENT_RULES,
    SECURITY_RULES,
    SERVER_RULES,
)
from tests.modules.generation.planning.support import project_from_documents

_IR = """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: "1"
groups:
  core: {}
operations:
  Ping:
    group:
      $ref: '#/groups/core'
    access: { authenticated: true }
    execution:
      rate_limits: [{ key: { trusted: caller }, limit: 5, window: { seconds: 60 } }]
"""

_PACK = """version: dryv.pack/v1alpha1
key: demo.pack
source: templates
info:
  title: Demo pack
  version: "1"
  purpose: backend
capabilities: { security: [authentication, rate-limit] }
selections:
  operations:
    subject: operation
    scope: each
templates:
  handler:
    $ref: '#/selections/operations'
"""


def test_every_security_rule_has_a_check() -> None:
    assert set(SECURITY_RULES) | set(SERVER_RULES) | set(EVENT_RULES) | APPLICATION_RULES == set(
        get_args(SecurityRule)
    )


def test_warns_only_about_rules_the_pack_does_not_handle() -> None:
    plan = plan_project(
        project_from_documents(
            ir=_IR,
            manifests={"demo": _PACK},
            resources=(
                TextFile(
                    path="packs/demo/templates/{handler}/$(subject.name.kebab).rs",
                    content="handler",
                ),
            ),
        )
    )

    assert plan.success, plan.diagnostics
    (warning,) = plan.diagnostics
    assert warning.severity == "warning"
    assert warning.code == "planner.pack.security_unhandled"
    assert "'#/operations/Ping' requires rate-limit-keys" in warning.message


def test_server_rules_apply_to_backends_only() -> None:
    from dryv.engine.modules.generation.planning.resolution import security

    assert {"read-paging", "read-bound", "operation-paging", "owner-assignment"} <= set(
        security.SERVER_RULES
    )
    assert not set(security.SERVER_RULES) & set(security.SECURITY_RULES)


def test_a_bound_use_case_pack_counts_as_enforcing_its_rules() -> None:
    from dryv.engine.contracts.generation.packs import DryvPack
    from dryv.engine.contracts.generation.usage.packs import PackActivation
    from dryv.engine.modules.generation.planning.resolution.security import delegated_rules

    usecase = DryvPack.model_validate(
        {
            "version": "dryv.pack/v1alpha1",
            "key": "test.orm",
            "source": "templates",
            "info": {"title": "Orm", "version": "1.0.0", "purpose": "persistence"},
            "capabilities": {"security": ["read-bound", "list-filters"]},
        }
    )
    activation = PackActivation.model_validate(
        {
            "source": {"ref": "#/sources/packs/orm", "path": "."},
            "destination": {"ref": "#/destinations/out"},
            "bind": {"operation.usecase": {"ref": "#/packs/orm"}},
        }
    )
    assert delegated_rules(activation, {"orm": usecase}) == {"read-bound", "list-filters"}
    assert delegated_rules(activation, {}) == frozenset()


def test_production_activation_stops_on_unhandled_requirements() -> None:
    project = project_from_documents(
        ir=_IR,
        manifests={"demo": _PACK},
        resources=(
            TextFile(
                path="packs/demo/templates/{handler}/$(subject.name.kebab).rs", content="handler"
            ),
        ),
    )
    usage = project.workspace.files[0]
    assert isinstance(usage, TextFile)
    changed = usage.model_copy(
        update={
            "content": usage.content.replace("    source:", "    production: true\n    source:")
        }
    )
    workspace = project.workspace.model_copy(
        update={"files": [changed, *project.workspace.files[1:]]}
    )
    plan = plan_project(project.model_copy(update={"workspace": workspace}))
    assert not plan.success
    assert not plan.artifacts
    assert any(
        problem.severity == "error" and "rate-limit-keys" in problem.message
        for problem in plan.diagnostics
    )


def test_production_rpc_dispatch_checks_only_selected_operation_plans() -> None:
    pack = _PACK.replace("scope: each", "scope: each\n    filter: { all: { facet: rpc } }")
    ir = (
        _IR
        + """
  Read:
    group: { $ref: '#/groups/core' }
    facets: { rpc: { method: core.read } }
"""
    )
    for timeout in ("", "    execution: { timeout: { seconds: 5 } }\n"):
        project = project_from_documents(
            ir=ir + timeout,
            manifests={"demo": pack},
            resources=(
                TextFile(
                    path="packs/demo/templates/{handler}/$(subject.name.kebab).rs",
                    content="handler",
                ),
            ),
        )
        usage = project.workspace.files[0]
        assert isinstance(usage, TextFile)
        project.workspace.files[0] = TextFile(
            path=usage.path,
            content=usage.content.replace("    source:", "    production: true\n    source:"),
        )
        plan = plan_project(project)
        if timeout:
            assert not plan.success
            assert any(
                d.code == "operation.execution.unsupported" and "#/operations/Read" in d.message
                for d in plan.diagnostics
            ), plan.diagnostics
        else:
            assert plan.success and not plan.diagnostics, plan.diagnostics
