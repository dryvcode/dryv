"""The Engine over JSON-RPC on stdio.

Handwritten: it converts between the types generated from this folder's contract and the Engine's
own models. `tests/test_server.py` fails when the two sets drift apart.
"""

import argparse
import asyncio
import base64
from uuid import uuid4
from collections.abc import Iterator
from contextlib import contextmanager

from dryv_jsonrpc_runtime import (
    CallContext,
    RpcError,
    ServerConfig,
    errors,
    serve_stdio,
)
from dryv_rpc_server import Dispatcher
from dryv_rpc_server.events import emit_artifact_generated
from dryv_rpc_server.services.engine_service import (
    CompareParams,
    ExportParams,
    DiscardParams,
    FinalizeParams,
    GenerateParams,
    IngestParams,
    PlanParams,
    PrepareParams,
    ValidateParams,
)
from dryv_types import models
from pydantic import TypeAdapter

from dryv.api.engine import (
    TemplateRendererAdapter,
    default_template_server_descriptor_paths,
)
from dryv.api.authoring.runtime import RuntimeAuthoringIngestionAdapter
from dryv.engine.contracts.engine.requests import (
    GenerateRequest,
    PlanRequest,
    PrepareRequest,
    ValidateRequest,
)
from dryv.engine.contracts.engine.results import GeneratedArtifact, PrepareResult
from dryv.engine.modules.authoring import (
    AuthoringIngestionError,
    AuthoringMaterializationError,
)
from dryv.engine.contracts.engine import GenerationTrace
from dryv.engine.modules.semantic.serialization import serialize_ir
from dryv.engine.runtime import DryvEngine

_ARTIFACT: TypeAdapter[models.EngineArtifact] = TypeAdapter(models.EngineArtifact)


def engine_request(
    params: PrepareParams | ValidateParams | PlanParams | GenerateParams,
) -> dict[str, object]:
    """The request as the Engine reads it: files are flat and binary content is bytes."""
    data = params.model_dump(mode="json", by_alias=True)
    files: list[dict[str, object]] = []
    for file in data["project"]["workspace"]["files"]:
        flat = {"kind": file["kind"], **file["value"]}
        if file["kind"] == "binary":
            flat["content"] = base64.b64decode(flat["content"], validate=True)
        files.append(flat)
    data["project"]["workspace"]["files"] = files
    # Build references select what was ingested; the Engine request never carries them.
    data.pop("build_id", None)
    data.pop("source_builds", None)
    if data["project"].get("authoring_locations") is None:
        data["project"].pop("authoring_locations", None)
    return data


def wire_prepare(result: PrepareResult) -> models.EnginePrepareResult:
    """Requirements are a tagged union on the wire, and so are the files one of them writes."""
    data = result.model_dump(
        mode="json", by_alias=False, exclude={"contract_version", "requirements"}
    )
    requirements: list[dict[str, object]] = []
    for requirement in result.requirements:
        value = requirement.model_dump(
            mode="json", by_alias=False, exclude={"operation", "writes"}
        )
        if requirement.operation == "workspace.apply":
            writes: list[dict[str, object]] = []
            for write in requirement.writes:
                content = write.content
                if isinstance(content, bytes):
                    content = base64.b64encode(content).decode("ascii")
                file = {"path": write.path, "content": content}
                writes.append({"kind": write.kind, "value": file})
            value["writes"] = writes
        requirements.append({"operation": requirement.operation, "value": value})
    data["requirements"] = requirements
    return models.EnginePrepareResult.model_validate(data)


def wire_artifact(artifact: GeneratedArtifact) -> models.EngineArtifact:
    value = artifact.model_dump(
        mode="json", by_alias=False, exclude={"kind", "action", "content"}
    )
    if artifact.kind == "text":
        value["content"] = artifact.content
    elif artifact.kind == "binary":
        value["content"] = base64.b64encode(artifact.content).decode("ascii")
    return _ARTIFACT.validate_python({"kind": artifact.kind, "value": value})


@contextmanager
def rejected_builds() -> Iterator[None]:
    """Tell the client why its build was refused instead of "internal error"."""
    try:
        yield
    except (
        AuthoringIngestionError,
        AuthoringMaterializationError,
        RuntimeError,
        ValueError,
    ) as error:
        raise RpcError(errors.INVALID_PARAMS, str(error)) from error


class EngineService:
    """One process serves one client, so a build id is also the compiler's session id."""

    def __init__(self, engine: DryvEngine, renderer: TemplateRendererAdapter) -> None:
        self._renderer = renderer
        self._trace: tuple[str, GenerationTrace] | None = None
        self._comparison = asyncio.Lock()
        self._engine = engine
        self._builds = RuntimeAuthoringIngestionAdapter()

    def _request[Request: (ValidateRequest, PlanRequest, GenerateRequest)](
        self,
        model: type[Request],
        params: ValidateParams | PlanParams | GenerateParams,
    ) -> Request:
        request = model.model_validate(engine_request(params))
        sources = dict(params.source_builds or {})
        build_id = params.build_id
        if build_id is None and not sources:
            return request
        with rejected_builds():
            project = self._builds.view_project(
                request.project,
                None,
                build_id,
                sources,
            )
        return request.model_copy(update={"project": project})

    async def ingest(
        self, params: IngestParams, context: CallContext
    ) -> models.EngineIngestResult:
        build_id = params.build_id
        with rejected_builds():
            try:
                for frame in params.frames:
                    await self._builds.ingest_frame(build_id, build_id, frame)
            except Exception:
                # A build with a refused frame must not be finalized later.
                self._builds.discard(build_id, build_id)
                raise
        return models.EngineIngestResult.model_validate(
            {"accepted": len(params.frames)}
        )

    async def finalize(
        self, params: FinalizeParams, context: CallContext
    ) -> models.EngineFinalizeResult:
        build_id = params.build_id
        with rejected_builds():
            completion = await self._builds.finalize(build_id, build_id)
        return models.EngineFinalizeResult.model_validate(
            {
                "build_id": build_id,
                "item_count": completion.item_count,
                "digest": completion.digest,
            }
        )

    async def export(
        self, params: ExportParams, context: CallContext
    ) -> models.EngineExportResult:
        with rejected_builds():
            document = self._builds.document(params.build_id, params.build_id)
            return models.EngineExportResult.model_validate(
                {
                    "build_id": params.build_id,
                    "document": serialize_ir(document, "json"),
                }
            )

    async def renderers(self, context: CallContext) -> models.EngineRenderersResult:
        return models.EngineRenderersResult.model_validate(
            {
                "configured": self._renderer.renderers,
                "connected": [
                    models.EngineRenderer.model_validate(server, from_attributes=True)
                    for server in self._renderer.connected_servers
                ],
            }
        )

    async def compare(
        self, params: CompareParams, context: CallContext
    ) -> models.EngineComparisonResult:
        """Inspect generated changes without transporting or applying artifacts or traces."""
        async with self._comparison:
            request = self._request(GenerateRequest, params.request)
            if params.previous is not None:
                if self._trace is None or params.previous != self._trace[0]:
                    raise RpcError(
                        errors.INVALID_PARAMS, "comparison trace unavailable"
                    )
                request = request.model_copy(update={"previous_trace": self._trace[1]})
            result = await self._engine.generate(request)
            data = result.model_dump(
                mode="json",
                include={"request_id", "success", "diagnostics", "change_analysis"},
            )
            data["trace_id"] = None
            if result.success and result.trace is not None:
                data["trace_id"] = uuid4().hex
            response = models.EngineComparisonResult.model_validate(data)
            if response.trace_id is not None and result.trace is not None:
                self._trace = response.trace_id, result.trace
            return response

    async def discard(
        self, params: DiscardParams, context: CallContext
    ) -> models.EngineDiscardResult:
        self._builds.discard(params.build_id, params.build_id)
        return models.EngineDiscardResult.model_validate({"build_id": params.build_id})

    async def prepare(
        self, params: PrepareParams, context: CallContext
    ) -> models.EnginePrepareResult:
        request = PrepareRequest.model_validate(engine_request(params))
        return wire_prepare(await self._engine.prepare(request))

    async def validate(
        self, params: ValidateParams, context: CallContext
    ) -> models.EngineValidationResult:
        result = await self._engine.validate(self._request(ValidateRequest, params))
        return models.EngineValidationResult.model_validate(
            result.model_dump(mode="json", by_alias=False, exclude={"contract_version"})
        )

    async def plan(
        self, params: PlanParams, context: CallContext
    ) -> models.EnginePlanResult:
        result = await self._engine.plan(self._request(PlanRequest, params))
        return models.EnginePlanResult.model_validate(
            result.model_dump(mode="json", by_alias=False, exclude={"contract_version"})
        )

    async def generate(
        self, params: GenerateParams, context: CallContext
    ) -> models.EngineGenerationResult:
        done = 0

        async def report(artifact: GeneratedArtifact) -> None:
            nonlocal done
            done += 1
            emit_artifact_generated(
                context,
                models.EngineGeneratedArtifact(
                    request_id=params.request_id, artifact=wire_artifact(artifact)
                ),
            )
            context.progress(message=artifact.path, done=done)

        result = await self._engine.generate(
            self._request(GenerateRequest, params), on_artifact=report
        )
        data = result.model_dump(
            mode="json", by_alias=False, exclude={"contract_version", "artifacts"}
        )
        data["artifacts"] = [wire_artifact(artifact) for artifact in result.artifacts]
        return models.EngineGenerationResult.model_validate(data)


async def serve(template_servers: list[str]) -> None:
    renderer = TemplateRendererAdapter.from_descriptor_paths(
        template_servers or default_template_server_descriptor_paths()
    )
    try:
        engine = DryvEngine(renderer)
        config = ServerConfig(daemon_version=engine.capabilities().engine_version)
        await serve_stdio(Dispatcher(engine=EngineService(engine, renderer)), config)
    finally:
        await renderer.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Serve the Dryv Engine on stdin and stdout."
    )
    parser.add_argument(
        "--template-server", action="append", default=[], help="a server manifest"
    )
    asyncio.run(serve(parser.parse_args().template_server))


if __name__ == "__main__":
    main()
