"""Shared parsing for HTTP and WebSocket authored-build continuations."""

from __future__ import annotations

from dataclasses import dataclass

from aiohttp import web
from dryv.engine.contracts.engine import EngineProject

from dryv.api.authoring import RuntimeAuthoringIngestionAdapter


@dataclass(frozen=True)
class AuthoredBuildSelection:
    source: str | None
    additional: dict[str, str]


def parse_build_selection(request: web.Request) -> AuthoredBuildSelection:
    sources = request.query.getall("authoringSource", [])
    if len(sources) > 1 or (sources and not sources[0]):
        raise ValueError("authoringSource must name exactly one source")
    builds: dict[str, str] = {}
    for item in request.query.getall("source", []):
        name, separator, build_id = item.partition(":")
        if not separator or not name or not build_id:
            raise ValueError(f"invalid authored source build reference {item!r}")
        if name in builds:
            raise ValueError(f"duplicate authored source build for {name!r}")
        builds[name] = build_id
    return AuthoredBuildSelection(source=sources[0] if sources else None, additional=builds)


def materialize_build_request(
    request: web.Request,
    project: EngineProject,
    runtime: RuntimeAuthoringIngestionAdapter,
) -> EngineProject:
    selection = parse_build_selection(request)
    return runtime.materialize_builds(
        project,
        request.match_info["session_id"],
        request.match_info["build_id"],
        source_name=selection.source,
        source_builds=selection.additional,
    )
