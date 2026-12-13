"""The Engine over JSON-RPC on stdio.

Handwritten: it converts between the types generated from this folder's contract and the Engine's
own models. `tests/test_server.py` fails when the two sets drift apart.
"""

import argparse
import asyncio
import base64

from dryv_jsonrpc_runtime import CallContext, ServerConfig, serve_stdio
from dryv_rpc_server import Dispatcher
from dryv_rpc_server.events import emit_artifact_generated
from dryv_rpc_server.services.engine_service import (
    GenerateParams,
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
from dryv.engine.contracts.engine.requests import (
    GenerateRequest,
    PlanRequest,
    PrepareRequest,
    ValidateRequest,
)
from dryv.engine.contracts.engine.results import GeneratedArtifact, PrepareResult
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


class EngineService:
    def __init__(self, engine: DryvEngine) -> None:
        self._engine = engine

    async def prepare(
        self, params: PrepareParams, context: CallContext
    ) -> models.EnginePrepareResult:
        request = PrepareRequest.model_validate(engine_request(params))
        return wire_prepare(await self._engine.prepare(request))

    async def validate(
        self, params: ValidateParams, context: CallContext
    ) -> models.EngineValidationResult:
        result = await self._engine.validate(
            ValidateRequest.model_validate(engine_request(params))
        )
        return models.EngineValidationResult.model_validate(
            result.model_dump(mode="json", by_alias=False, exclude={"contract_version"})
        )

    async def plan(
        self, params: PlanParams, context: CallContext
    ) -> models.EnginePlanResult:
        result = await self._engine.plan(
            PlanRequest.model_validate(engine_request(params))
        )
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
            GenerateRequest.model_validate(engine_request(params)), on_artifact=report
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
        await serve_stdio(Dispatcher(engine=EngineService(engine)), config)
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
