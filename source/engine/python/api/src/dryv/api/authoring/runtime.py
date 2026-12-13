from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field

from dryv.engine.contracts.engine import EngineProject
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.authoring import (
    AuthoringIngestionManager,
    AuthoringSourceLocation,
    materialize_authored_project,
)
from dryv.engine.modules.semantic.loading import load_project_entrypoint

from .stream import AuthoringIngestionCompletion


def _runtime_resource_name(session_id: str, build_id: str) -> str:
    correlation = f"{session_id}\0{build_id}".encode()
    token = hashlib.sha256(correlation).hexdigest()[:24]
    return f".dryv/runtime/{token}.ir.json"


@dataclass(slots=True)
class RuntimeAuthoringIngestionAdapter:
    """API-facing async adapter over Engine-owned authoring Runtime behavior."""

    manager: AuthoringIngestionManager = field(default_factory=AuthoringIngestionManager)

    async def ingest_frame(self, session_id: str, build_id: str, frame: str) -> None:
        self.manager.ingest_frame(session_id, build_id, frame)

    async def finalize(self, session_id: str, build_id: str) -> AuthoringIngestionCompletion:
        completion = self.manager.finalize(session_id, build_id)
        return AuthoringIngestionCompletion(
            completed=completion.completed,
            item_count=completion.item_count,
            digest=completion.digest,
        )

    async def cancel(self, session_id: str, build_id: str) -> None:
        self.manager.cancel(session_id, build_id)

    def document(self, session_id: str, build_id: str) -> DryvIR:
        """Return one completed authored document without consuming its build continuation."""

        completion = self.manager.completed(session_id, build_id)
        if completion is None:
            raise RuntimeError("completed authoring document is not available")
        return completion.document

    def source_locations(
        self, session_id: str, build_id: str
    ) -> Mapping[str, AuthoringSourceLocation]:
        """Where the records of a completed build were authored; empty when unknown."""

        completion = self.manager.completed(session_id, build_id)
        return {} if completion is None else completion.source_provenance

    def take_document(self, session_id: str, build_id: str) -> DryvIR:
        return self.manager.take_document(session_id, build_id)

    def materialize_project(
        self,
        project: EngineProject,
        session_id: str,
        build_id: str,
        *,
        source_name: str | None = None,
    ) -> EngineProject:
        """Consume one completed authored IR and create its downstream project view."""

        locations = self.source_locations(session_id, build_id)
        runtime_ir = self.take_document(session_id, build_id)
        return materialize_authored_project(
            project,
            runtime_ir,
            runtime_path=_runtime_resource_name(session_id, build_id),
            source_name=source_name,
            source_locations=locations,
        )

    def materialize_builds(
        self,
        project: EngineProject,
        session_id: str,
        build_id: str,
        *,
        source_name: str | None = None,
        source_builds: Mapping[str, str] | None = None,
    ) -> EngineProject:
        """Validate the complete continuation before consuming any completed build."""
        builds = self._source_builds(project, build_id, source_name, source_builds)
        project = self.view_builds(project, session_id, builds)
        for name in sorted(builds):
            self.take_document(session_id, builds[name])
        return project

    def _source_builds(
        self,
        project: EngineProject,
        build_id: str | None,
        source_name: str | None,
        source_builds: Mapping[str, str] | None,
    ) -> dict[str, str]:
        usage = load_project_entrypoint(project)
        if not isinstance(usage, DryvUsage):
            raise ValueError("authored builds require a usage document")
        builds = dict(source_builds or {})
        if build_id is not None:
            primary = source_name if source_name is not None else usage.authoring_source_name
            if primary in builds:
                raise ValueError(f"duplicate authored source build for {primary!r}")
            builds[primary] = build_id
        if len(set(builds.values())) != len(builds):
            raise ValueError("each authoring source requires a distinct build")
        return builds

    def view_builds(
        self, project: EngineProject, session_id: str | None, builds: Mapping[str, str]
    ) -> EngineProject:
        """The project as generation reads it, leaving every build available for reuse.

        A `session_id` of None means each build is its own session.
        """
        # Engine materialization validates source names, source kinds and path collisions.
        for name in sorted(builds):
            build = builds[name]
            session = build if session_id is None else session_id
            project = materialize_authored_project(
                project,
                self.document(session, build),
                runtime_path=_runtime_resource_name(session, build),
                source_name=name,
                source_locations=self.source_locations(session, build),
            )
        return project

    def view_project(
        self,
        project: EngineProject,
        session_id: str | None,
        build_id: str | None,
        source_builds: Mapping[str, str] | None = None,
    ) -> EngineProject:
        """`view_builds` for a primary build and named source builds."""
        builds = self._source_builds(project, build_id, None, source_builds)
        return self.view_builds(project, session_id, builds)

    def discard(self, session_id: str, build_id: str) -> None:
        """Release an active or completed authoring result."""

        self.manager.cancel(session_id, build_id)
