"""What a pack can read about the websocket facet, event emission and event listeners.

These pin the current reach of the Engine's context for a pack that generates a socket or event server:
the `websocket` facet exposes its path, an Operation exposes the Events it emits (`emits`), and an Event
exposes its payload and listeners. The audit note `docs/design/archive/rpc-facet-plan.md` refers to them.
"""

from __future__ import annotations

from typing import Any, cast

import yaml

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

_PACK = """\
version: dryv.pack/v1alpha1
key: sockets.pack
source: templates
info:
  title: Sockets
  version: "1"
selections:
  socket-operations:
    subject: operation
    filter:
      all: { facet: websocket }
    scope: each
  events:
    subject: event
    scope: each
templates:
  socket:
    $ref: '#/selections/socket-operations'
  event:
    $ref: '#/selections/events'
"""


def _project(ir: str | None = None) -> EngineProject:
    return project_from_documents(
        ir=ir or load_canonical_ir_scenario("complete").content,
        manifests={"sockets": _PACK},
        resources=(
            TextFile(
                path="packs/sockets/templates/{socket}/$(subject.name.kebab).txt", content="s"
            ),
            TextFile(path="packs/sockets/templates/{event}/$(subject.name.kebab).txt", content="e"),
        ),
    )


def _context(
    template: str, subject: str, paths: tuple[str, ...], *, ir: str | None = None, suffix: str = ""
) -> dict[str, Any]:
    project = _project(ir)
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    artifact = next(
        item
        for item in plan.artifacts
        if item.template_key == template and item.workspace_path.endswith(suffix)
    )
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(
                exact=tuple(ExactContextRequirement(path=p) for p in sorted(paths))
            ),
            InvocationEnvelope(subject=cast(Any, subject), scope="each"),
        ),
    )
    return cast(dict[str, Any], context.root)


def test_a_pack_selects_operations_by_the_websocket_facet_and_reads_its_path() -> None:
    root = _context(
        "socket",
        "operation",
        ("operation.facets.websocket.path.local", "operation.emits[].name.raw"),
    )
    operation = root["operation"]
    assert operation["facets"]["websocket"]["path"]["local"] == "/users/socket"
    # The Events an Operation emits are visible next to the socket path.
    assert [item["name"]["raw"] for item in operation["emits"]] == ["UserCreated"]


def test_approval_reaches_the_pack_as_resolved_inputs() -> None:
    root = _context(
        "socket",
        "operation",
        (
            "operation.execution.approval[].field.raw",
            "operation.execution.approval[].direction",
        ),
    )
    assert root["operation"]["execution"]["approval"] == [
        {"direction": "input", "field": {"raw": "externalCustomerId"}}
    ]


def test_an_event_exposes_its_payload_and_listeners_to_a_pack() -> None:
    root = _context(
        "event",
        "event",
        ("event.name.raw", "event.listeners[].kind", "event.payload.kind"),
    )
    event = root["event"]
    assert isinstance(event["name"]["raw"], str)
    assert isinstance(event["listeners"], list)


def test_event_scope_and_policy_groups_reach_the_pack() -> None:
    ir = yaml.safe_load(load_canonical_ir_scenario("complete").content)
    policy = {"$ref": "#/policies/core.Ownership"}
    ir["policies"]["core.Ownership"]["context"] = {
        "provides": {"userId": {"$ref": "#/properties/primitives/UserId"}}
    }
    ir["events"]["UserCreated"]["live"] = {
        "path": "/updates",
        "policies": [
            policy,
            {
                "either": [
                    {"$ref": "#/policies/core.Authenticated"},
                    {"$ref": "#/policies/administration.Administrator"},
                ]
            },
        ],
        "scope": {
            "bindings": [
                {
                    "target": {"$ref": "#/schemas/UserProfile", "field": "id"},
                    "source": {"policy": policy, "name": "userId"},
                }
            ]
        },
    }
    root = _context(
        "event",
        "event",
        (
            "event.live.path",
            "event.live.across",
            "event.live.policies[].any_of[].id",
            "event.live.bindings[].field.raw",
            "event.live.bindings[].policy.id",
            "event.live.bindings[].name.raw",
            "event.live.bindings[].any_of",
            "event.live.bindings[].optional",
            "event.live.bindings[].nullable",
            "event.live.bindings[].value.kind",
        ),
        ir=yaml.safe_dump(ir),
        suffix="user-created.txt",
    )
    live = root["event"]["live"]
    assert live["path"] == "/updates" and not live["across"]
    assert [len(group["any_of"]) for group in live["policies"]] == [1, 2]
    (binding,) = live["bindings"]
    assert binding["field"]["raw"] == "id" and binding["name"]["raw"] == "userId"
    assert binding["policy"] == live["policies"][0]["any_of"][0]
    assert not (binding["optional"] or binding["nullable"] or binding["any_of"])


def test_audit_projects_only_the_fixed_metadata() -> None:
    root = _context(
        "socket",
        "operation",
        ("operation.execution.audit.required", "operation.execution.audit.fields"),
    )
    assert root["operation"]["execution"]["audit"] == {
        "required": True,
        "fields": ["operation", "time", "actor", "outcome", "request_id"],
    }
