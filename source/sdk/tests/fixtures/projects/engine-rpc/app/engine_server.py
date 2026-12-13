"""The handwritten part: the generated server calling the Engine that already exists."""

import asyncio
from uuid import uuid4

from dryv_jsonrpc_runtime import CallContext, ServerConfig, serve_stdio
from dryv_rpc_server import Dispatcher
from dryv_rpc_server.services.engine_service import ValidateParams
from dryv_types import models
from dryv_types.models.engine_virtual_file_union import EngineVirtualFileText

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
            request_id=uuid4().hex,
            project=EngineProject(
                entrypoint=project.entrypoint,
                workspace=VirtualWorkspace(
                    files=[
                        TextFile(path=file.value.path, content=file.value.content)
                        for file in project.workspace.files
                        if isinstance(file, EngineVirtualFileText)
                    ]
                ),
            ),
        )
        result = await self._engine.validate(request)
        return models.EngineValidationResult.model_validate(
            result.model_dump(mode="json", include={"valid", "diagnostics"})
        )


if __name__ == "__main__":
    asyncio.run(
        serve_stdio(Dispatcher(engine=Engine()), ServerConfig(daemon_version="0.1.0"))
    )
