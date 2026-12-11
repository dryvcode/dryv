"""Materialize completed authored Runtime IR as an in-memory IR-backed project.

The transformation lives in the Engine because changing an authored usage source
into its canonical Runtime IR equivalent is Dryv semantic/runtime behavior. The
API only chooses when to request this transformation for a completed build.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualWorkspace
from dryv.engine.contracts.engine.tracing import AuthoringSourceLocation as TraceSourceLocation
from dryv.engine.contracts.generation.usage import AuthorSource, DryvUsage, IRSource
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.loading import load_project_entrypoint
from dryv.engine.modules.semantic.serialization import canonical_ir_json

from .provenance import AuthoringSourceLocation


class AuthoringMaterializationError(RuntimeError):
    """Raised when a completed authored document cannot continue as a project."""


def _usage_json(usage: DryvUsage) -> str:
    payload = usage.model_dump(mode="json", by_alias=True, exclude_none=True)
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def materialize_authored_project(
    project: EngineProject,
    runtime_ir: DryvIR,
    *,
    runtime_path: str,
    source_name: str | None = None,
    source_locations: Mapping[str, AuthoringSourceLocation] | None = None,
) -> EngineProject:
    """Return an equivalent virtual project whose usage source is canonical IR.

    ``source_name`` picks which declared authoring source the Runtime IR
    materializes; by default it is the project-level activation's source.

    No caller filesystem is mutated. The original authored entrypoint remains an
    input/provenance resource, while the project entrypoint is replaced only in
    this derived virtual workspace for downstream Engine validation/planning.
    """

    entrypoint = load_project_entrypoint(project)
    if not isinstance(entrypoint, DryvUsage):
        raise AuthoringMaterializationError(
            f"engine entrypoint {project.entrypoint!r} is not a dryv.usage document"
        )
    resolved_name = source_name if source_name is not None else entrypoint.authoring_source_name
    materialized_source = entrypoint.sources.authoring.get(resolved_name)
    if materialized_source is None:
        raise AuthoringMaterializationError(
            f"authoring source {resolved_name!r} is not declared in the usage document"
        )
    if not isinstance(materialized_source, AuthorSource):
        raise AuthoringMaterializationError(
            "authoring Runtime IR can only materialize a usage source of type 'authoring'"
        )

    if runtime_ir.version != "dryv.ir/v1alpha1":
        raise AuthoringMaterializationError(
            f"unsupported authored Runtime IR version {runtime_ir.version!r}"
        )

    if runtime_path == project.entrypoint:
        raise AuthoringMaterializationError("runtime IR path must differ from the usage entrypoint")
    if any(resource.path == runtime_path for resource in project.workspace.files):
        raise AuthoringMaterializationError(
            f"runtime IR path collides with supplied project resource {runtime_path!r}"
        )

    resolved_sources = entrypoint.sources.model_copy(
        update={
            "authoring": {
                **entrypoint.sources.authoring,
                resolved_name: IRSource(type="ir", path=runtime_path),
            }
        }
    )
    resolved_usage = entrypoint.model_copy(update={"sources": resolved_sources})
    files = [
        resource for resource in project.workspace.files if resource.path != project.entrypoint
    ]
    files.append(
        TextFile(
            path=project.entrypoint,
            content=_usage_json(resolved_usage),
        )
    )
    files.append(TextFile(path=runtime_path, content=canonical_ir_json(runtime_ir)))

    locations = {
        ref: TraceSourceLocation(path=item.path, line=item.line, column=item.column)
        for ref, item in (source_locations or {}).items()
    }
    return EngineProject(
        entrypoint=project.entrypoint,
        workspace=VirtualWorkspace(files=files),
        authoring_locations={**project.authoring_locations, resolved_name: locations},
    )
