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
