from __future__ import annotations

import asyncio
import json

from aiohttp import ClientWebSocketResponse, WSMsgType, web
from aiohttp.test_utils import TestClient, TestServer
from dryv.engine.runtime import create_engine

from dryv.api.activity import ActivityHub
from dryv.api.contracts.api import (
    CLIENT_SESSION_PROTOCOL_VERSION,
    ActivityEventKind,
    ActivityStreamKind,
    ActivityStreamRef,
    ClientHello,
    ClientKind,
    SubscriptionRequest,
)
from dryv.api.server import create_app


def test_activity_hub_broadcasts_one_project_stream_to_many_clients() -> None:
    async def scenario() -> None:
        hub = ActivityHub()
        stream = ActivityStreamRef(kind=ActivityStreamKind.PROJECT, id="project-demo")
        first = hub.open_client(ClientHello("cli-one", ClientKind.CLI, "test"))
        second = hub.open_client(ClientHello("cli-two", ClientKind.CLI, "test"))
        hub.subscribe(first.session_id, SubscriptionRequest(stream))
        hub.subscribe(second.session_id, SubscriptionRequest(stream))

        published = hub.publish(
            ActivityEventKind.PLAN_COMPLETED,
            (stream,),
            request_id="plan-1",
            project_session_id="project-demo",
            state="success",
            artifact_count=3,
        )
        assert len(published) == 1

        first_event = await asyncio.wait_for(hub.next_event(first.session_id), timeout=1)
        second_event = await asyncio.wait_for(hub.next_event(second.session_id), timeout=1)
        assert first_event.event_id == second_event.event_id
        assert first_event.sequence == second_event.sequence == 1
        assert first_event.kind is ActivityEventKind.PLAN_COMPLETED
        assert second_event.artifact_count == 3

    asyncio.run(scenario())


def _validate_request() -> dict[str, object]:
    return {
        "contract_version": "dryv.engine/v1alpha1",
        "operation": "validate",
        "request_id": "validate-shared",
        "project": {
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
                            "  demo:\n"
                            "    source: { $ref: '#/sources/packs/local', path: demo }\n"
                            "    destination: { $ref: '#/destinations/output' }\n"
                        ),
                    },
                    {
                        "kind": "text",
                        "path": "packs/demo/dryv.pack.yaml",
                        "content": (
                            "version: dryv.pack/v1alpha1\n"
                            "key: demo\n"
                            "info:\n"
                            "  title: Demo pack\n"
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
                            "        source: selectedId\n"
                            "      item:\n"
                            "        source: selected\n"
                            "templates:\n"
                            "  schema:\n"
                            "    renderer:\n"
                            "      $ref: '#/requires/renderers/jinja'\n"
                            "    resource: templates/schema.j2\n"
                            "    configuration:\n"
                            "      keepTrailingNewline: true\n"
                            "artifacts:\n"
                            "  schema:\n"
                            "    selection:\n"
                            "      $ref: '#/selections/schemas'\n"
                            "    context:\n"
                            "      $ref: '#/contexts/schema'\n"
                            "    template:\n"
                            "      $ref: '#/templates/schema'\n"
                            "    role: type\n"
                            "    destination:\n"
                            "      $ref: '#/requires/destinations/source'\n"
                            "    path: types/{selected}.py\n"
                        ),
                    },
                    {
                        "kind": "text",
                        "path": "packs/demo/templates/schema.j2",
                        "content": "schema {{ name }} abstract={{ item.abstract }}\n",
                    },
                    {
                        "kind": "text",
                        "path": "dryv.ir.yaml",
                        "content": (
                            """version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: '1'
schemas:
  User:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""
                        ),
                    },
                ]
            },
        },
    }


async def _open_session(
    client: TestClient[web.Request, web.Application],
    client_id: str,
) -> tuple[ClientWebSocketResponse, str]:
    socket = await client.ws_connect("/v1/session")
    await socket.send_str(
        json.dumps(
            {
                "type": "client.hello",
                "protocolVersion": CLIENT_SESSION_PROTOCOL_VERSION,
                "clientId": client_id,
                "kind": "CLI",
                "version": "test",
            }
        )
    )
    opened_message = await socket.receive(timeout=1)
    assert opened_message.type is WSMsgType.TEXT
    opened = json.loads(opened_message.data)
    assert opened["type"] == "session.opened"
    session_id = opened["sessionId"]
    assert isinstance(session_id, str)
    return socket, session_id


async def _subscribe_project(
    socket: ClientWebSocketResponse,
    project_id: str,
) -> None:
    await socket.send_str(
        json.dumps(
            {
                "type": "session.subscribe",
                "stream": {"kind": "project", "id": project_id},
            }
        )
    )
    opened_message = await socket.receive(timeout=1)
    assert opened_message.type is WSMsgType.TEXT
    opened = json.loads(opened_message.data)
    assert opened["type"] == "subscription.opened"
    assert opened["stream"] == {"kind": "project", "id": project_id}


def test_two_websocket_clients_watch_the_same_project_operation() -> None:
    async def scenario() -> None:
        client = TestClient(TestServer(create_app(create_engine())))
        await client.start_server()
        try:
            first, first_session_id = await _open_session(client, "cli-one")
            second, _ = await _open_session(client, "cli-two")
            await _subscribe_project(first, "project-demo")
            await _subscribe_project(second, "project-demo")

            response = await client.post(
                "/v1/validate",
                json=_validate_request(),
                headers={
                    "Dryv-Project-Session": "project-demo",
                    "Dryv-Client-Session": first_session_id,
                },
            )
            assert response.status == 200
            validation = await response.json()
            assert validation["valid"] is True, validation["diagnostics"]

            first_events = [
                json.loads((await first.receive(timeout=1)).data),
                json.loads((await first.receive(timeout=1)).data),
            ]
            second_events = [
                json.loads((await second.receive(timeout=1)).data),
                json.loads((await second.receive(timeout=1)).data),
            ]
            assert [event["kind"] for event in first_events] == [
                "validate.started",
                "validate.completed",
            ]
            assert [event["kind"] for event in second_events] == [
                "validate.started",
                "validate.completed",
            ]
            assert first_events[0]["eventId"] == second_events[0]["eventId"]
            assert first_events[1]["eventId"] == second_events[1]["eventId"]
            assert first_events[0]["actorClientSessionId"] == first_session_id
            assert second_events[1]["state"] == "valid"

            await first.close()
            await second.close()
        finally:
            await client.close()

    asyncio.run(scenario())
