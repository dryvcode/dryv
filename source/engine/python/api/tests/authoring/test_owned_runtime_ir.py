from __future__ import annotations

import asyncio
from typing import cast

from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.server import create_app


def _project(ir: str) -> dict[str, object]:
    return {
        "entrypoint": "dryv.yaml",
        "workspace": {
            "files": [
                {
                    "kind": "text",
                    "path": "dryv.yaml",
                    "content": (
                        "version: dryv/v1alpha1\n"
                        "sources:\n"
                        "  authoring:\n"
                        "    ir: { type: ir, path: dryv.ir.yaml }\n"
                        "  packs:\n"
                        "    local: { path: packs }\n"
                        "destinations:\n"
                        "  output: { path: generated }\n"
                        "authoring:\n"
                        "  source: { $ref: '#/sources/authoring/ir' }\n"
                        "packs:\n"
                        "  validation:\n"
                        "    source: { $ref: '#/sources/packs/local', path: validation }\n"
                        "    destination: { $ref: '#/destinations/output' }\n"
                    ),
                },
                {"kind": "text", "path": "dryv.ir.yaml", "content": ir},
                {
                    "kind": "text",
                    "path": "packs/validation/dryv.pack.yaml",
                    "content": (
                        "version: dryv.pack/v1alpha1\n"
                        "key: validation\n"
                        "info:\n"
                        "  title: Validation pack\n"
                        "  version: '1'\n"
                        "requires:\n"
                        "  renderers:\n"
                        "    jinja:\n"
                        "      name: jinja\n"
                        "  destinations:\n"
                        "    source: {}\n"
                        "selections:\n"
                        "  schemas:\n"
                        "    from: schemas\n"
                        "contexts:\n"
                        "  schema:\n"
                        "    fields:\n"
                        "      name:\n"
                        "        source: selected-id\n"
                        "templates:\n"
                        "  schema:\n"
                        "    renderer:\n"
                        "      $ref: '#/requires/renderers/jinja'\n"
                        "    resource: templates/schema.j2\n"
                        "artifacts:\n"
                        "  schema:\n"
                        "    selection:\n"
                        "      $ref: '#/selections/schemas'\n"
                        "    context:\n"
                        "      $ref: '#/contexts/schema'\n"
                        "    template:\n"
                        "      $ref: '#/templates/schema'\n"
                        "    role: validation\n"
                        "    destination:\n"
                        "      $ref: '#/requires/destinations/source'\n"
                        "    path: validation/{selected}.txt\n"
                    ),
                },
                {
                    "kind": "text",
                    "path": "packs/validation/templates/schema.j2",
                    "content": "{{ name }}\n",
                },
            ]
        },
    }


def _request(ir: str, request_id: str) -> dict[str, object]:
    return {
        "contract_version": "dryv.engine/v1alpha1",
        "operation": "validate",
        "request_id": request_id,
        "project": _project(ir),
    }


async def _validate(ir: str, request_id: str) -> dict[str, object]:
    client = TestClient(TestServer(create_app(create_engine())))
    await client.start_server()
    try:
        response = await client.post("/v1/validate", json=_request(ir, request_id))
        assert response.status == 200
        return cast(dict[str, object], await response.json())
    finally:
        await client.close()


def test_api_accepts_operation_owned_exposure_ir() -> None:
    ir = """version: dryv.ir/v1alpha1
key: owned
info:
  title: Owned
  version: '1'
groups:
  users: {}
features:
  users.Directory:
    group:
      $ref: '#/groups/users'
schemas:
  users.User:
    group:
      $ref: '#/groups/users'
operations:
  users.ListUsers:
    group:
      $ref: '#/groups/users'
    feature:
      $ref: '#/features/users.Directory'
    role: list
    output:
      value:
        $ref: '#/schemas/users.User'
    facets:
      http:
        method: GET
        path: /users
        outputs:
          - port:
              $ref: '#/operations/users.ListUsers'
              direction: output
            response:
              status: 200
"""
    payload = asyncio.run(_validate(ir, "owned-runtime-ir"))
    assert payload["valid"] is True, payload["diagnostics"]


def test_api_accepts_view_owned_interaction_ir() -> None:
    ir = """version: dryv.ir/v1alpha1
key: interaction
info:
  title: Interaction
  version: '1'
groups:
  users: {}
properties:
  primitives:
    users.Id:
      group:
        $ref: '#/groups/users'
      type: string
      kind: text
schemas:
  users.User:
    group:
      $ref: '#/groups/users'
    fields:
      id:
        kind: property
        $ref: '#/properties/primitives/users.Id'
operations:
  users.GetUser:
    group:
      $ref: '#/groups/users'
    input:
      fields:
        - name: userId
          value:
            $ref: '#/properties/primitives/users.Id'
    output:
      value:
        $ref: '#/schemas/users.User'
surfaces:
  users.Web:
    kind: web
views:
  users.UserDetails:
    group:
      $ref: '#/groups/users'
    context:
      userId:
        $ref: '#/properties/primitives/users.Id'
    parts:
      lookup:
        kind: invoke
        operation:
          $ref: '#/operations/users.GetUser'
        context:
          - target:
              $ref: '#/operations/users.GetUser'
              direction: input
              field: userId
            source:
              $ref: '#/views/users.UserDetails'
              context: userId
      details:
        kind: present
        source:
          port:
            $ref: '#/operations/users.GetUser'
            direction: output
          select:
            - [id]
    presentations:
      web:
        surface:
          $ref: '#/surfaces/users.Web'
"""
    payload = asyncio.run(_validate(ir, "view-owned-interaction"))
    assert payload["valid"] is True, payload["diagnostics"]


def test_api_rejects_removed_root_exposure_registry() -> None:
    ir = (
        "version: dryv.ir/v1alpha1\n"
        "key: legacy\n"
        "info:\n"
        "  title: Legacy\n"
        "  version: '1'\n"
        "exposures: {}\n"
    )
    payload = asyncio.run(_validate(ir, "removed-root-exposure"))
    assert payload["valid"] is False
    assert payload["diagnostics"]


def test_api_rejects_removed_root_presentation_registry() -> None:
    ir = (
        "version: dryv.ir/v1alpha1\n"
        "key: legacy-presentation\n"
        "info:\n"
        "  title: Legacy\n"
        "  version: '1'\n"
        "presentations: {}\n"
    )
    payload = asyncio.run(_validate(ir, "removed-root-presentation"))
    assert payload["valid"] is False
    assert payload["diagnostics"]


def test_api_rejects_removed_broad_part_shape() -> None:
    ir = """version: dryv.ir/v1alpha1
key: legacy-part
info:
  title: Legacy
  version: '1'
views:
  Legacy:
    group:
      $ref: '#/groups/default'
    parts:
      old:
        presents: {}
        collects: {}
groups:
  default:
    description: Default owning group
"""
    payload = asyncio.run(_validate(ir, "removed-broad-part"))
    assert payload["valid"] is False
    assert payload["diagnostics"]
