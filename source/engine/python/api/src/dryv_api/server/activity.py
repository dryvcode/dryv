"""Request correlation helpers for shared Dryv activity streams."""

from __future__ import annotations

from dataclasses import dataclass

from aiohttp import web

from dryv_api.activity import ActivityHub
from dryv_api.contracts.api import ActivityEventKind, ActivityStreamKind, ActivityStreamRef

PROJECT_SESSION_HEADER = "Dryv-Project-Session"
CLIENT_SESSION_HEADER = "Dryv-Client-Session"
PROJECT_SESSION_QUERY = "projectSession"
CLIENT_SESSION_QUERY = "clientSession"


@dataclass(frozen=True, slots=True)
class ActivityContext:
    project_session_id: str | None = None
    client_session_id: str | None = None
    build_id: str | None = None

    @property
    def streams(self) -> tuple[ActivityStreamRef, ...]:
        streams: list[ActivityStreamRef] = []
        if self.project_session_id is not None:
            streams.append(
                ActivityStreamRef(
                    kind=ActivityStreamKind.PROJECT,
                    id=self.project_session_id,
                )
            )
        if self.build_id is not None:
            streams.append(ActivityStreamRef(kind=ActivityStreamKind.BUILD, id=self.build_id))
        return tuple(streams)


def _correlation_value(request: web.Request, query: str, header: str) -> str | None:
    raw = request.query.get(query) or request.headers.get(header)
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if len(value) > 160:
        raise ValueError(f"{header} must not exceed 160 characters")
    return value


def activity_context(
    request: web.Request,
    hub: ActivityHub | None,
    *,
    build_id: str | None = None,
) -> ActivityContext:
    project_session_id = _correlation_value(
        request,
        PROJECT_SESSION_QUERY,
        PROJECT_SESSION_HEADER,
    )
    client_session_id = _correlation_value(
        request,
        CLIENT_SESSION_QUERY,
        CLIENT_SESSION_HEADER,
    )
    if client_session_id is not None and (hub is None or not hub.is_connected(client_session_id)):
        client_session_id = None
    return ActivityContext(
        project_session_id=project_session_id,
        client_session_id=client_session_id,
        build_id=build_id,
    )


def publish_activity(
    hub: ActivityHub | None,
    context: ActivityContext,
    kind: ActivityEventKind,
    *,
    request_id: str | None = None,
    state: str | None = None,
    message: str | None = None,
    artifact_count: int | None = None,
    record_count: int | None = None,
) -> None:
    if hub is None:
        return
    hub.publish(
        kind,
        context.streams,
        request_id=request_id,
        build_id=context.build_id,
        project_session_id=context.project_session_id,
        actor_client_session_id=context.client_session_id,
        state=state,
        message=message,
        artifact_count=artifact_count,
        record_count=record_count,
    )
