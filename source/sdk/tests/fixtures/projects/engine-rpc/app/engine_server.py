"""The handwritten part: the generated server calling the Engine that already exists."""

import asyncio

from dryv_jsonrpc_runtime import CallContext, RpcError, ServerConfig, serve_stdio
from dryv_rpc_server import Dispatcher
from dryv_rpc_server.services.engine_service import (
    GenerateParams,
    PlanParams,
    ValidateParams,
)
from dryv_types import models
from dryv_types.models.engine_file_union import EngineFileText

from dryv.engine.contracts.engine.files import TextFile, VirtualWorkspace
from dryv.engine.contracts.engine.requests import EngineProject, ValidateRequest
from dryv.engine.runtime import DryvEngine


class Engine:
    def __init__(self) -> None:
        self._engine = DryvEngine()

    async def validate(
        self, params: ValidateParams, context: CallContext
    ) -> models.EngineValidationResult:
        project = params.project
        request = ValidateRequest(
            request_id=params.request_id,
            project=EngineProject(
                entrypoint=project.entrypoint,
                workspace=VirtualWorkspace(
                    files=[
                        TextFile(path=file.value.path, content=file.value.content)
                        for file in project.workspace.files
                        if isinstance(file, EngineFileText)
                    ]
                ),
            ),
        )
        result = await self._engine.validate(request)
        return models.EngineValidationResult.model_validate(
            result.model_dump(
                mode="json", include={"request_id", "valid", "diagnostics"}
            )
        )

    # The proof covers validate; the Engine's models move to the contract before these two.
    async def plan(
        self, params: PlanParams, context: CallContext
    ) -> models.EnginePlanResult:
        raise RpcError(1002, "not available")

    async def generate(
        self, params: GenerateParams, context: CallContext
    ) -> models.EngineGenerationResult:
        raise RpcError(1002, "not available")


if __name__ == "__main__":
    asyncio.run(
        serve_stdio(Dispatcher(engine=Engine()), ServerConfig(daemon_version="0.1.0"))
    )
