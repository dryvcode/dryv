from __future__ import annotations

import asyncio
import unittest

from dryv.engine.contracts.engine import (
    EngineProject,
    PrepareRequest,
    PrepareResult,
    TextFile,
    VirtualWorkspace,
)
from dryv.engine.contracts.engine.environment import (
    EnvironmentCapabilities,
    EnvironmentReport,
    EnvironmentRequest,
    EnvironmentResponse,
    EnvironmentSuccessResult,
    PackageFact,
    PackageInspectResult,
    PackageInstallResult,
    ProviderEnsureResult,
    ProviderFact,
)
from dryv.engine.modules.execution.environment import prepare_project
from dryv.engine.modules.semantic.loading.backends import builtin_author_manifest

from dryv.api.engine.environment import EnvironmentOrchestrator


class PreparationEngine:
    async def prepare(self, request: PrepareRequest) -> PrepareResult:
        return prepare_project(request)


_MANIFEST = builtin_author_manifest("dryv.python")
assert _MANIFEST is not None
_AUTHOR = _MANIFEST.author
_COMPILER = _MANIFEST.compiler


class FixtureEnvironmentClient:
    def __init__(self) -> None:
        self.operations: list[str] = []

    async def execute(self, request: EnvironmentRequest) -> EnvironmentResponse:
        operation = request.requirement.operation
        self.operations.append(operation)
        result: EnvironmentSuccessResult

        if operation == "package.inspect":
            result = PackageInspectResult(
                fact=PackageFact(
                    ecosystem=_AUTHOR.ecosystem,
                    package=_AUTHOR.package,
                    scope="project",
                    installed=False,
                    version_constraint=_AUTHOR.versions.supported,
                    satisfies_constraint=False,
                )
            )
        elif operation == "package.install":
            result = PackageInstallResult(
                fact=PackageFact(
                    ecosystem=_AUTHOR.ecosystem,
                    package=_AUTHOR.package,
                    scope="project",
                    installed=True,
                    version="0.4.1",
                    version_constraint=_AUTHOR.versions.supported,
                    satisfies_constraint=True,
                )
            )
        elif operation == "provider.ensure":
            result = ProviderEnsureResult(
                fact=ProviderFact(
                    kind="authoring-compiler",
                    implementation="dryv.python",
                    version=_COMPILER.version,
                    executable="dryv-py",
                    ready=True,
                    author_version="0.4.1",
                    author_compatibility=_COMPILER.author_compatibility,
                    author_compatible=True,
                )
            )
        else:
            raise AssertionError(f"unexpected operation: {operation}")

        return EnvironmentResponse(
            session_id=request.session_id,
            build_id=request.build_id,
            request_id=request.request_id,
            result=result,
        )


def _project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content="""version: dryv/v1alpha1
sources:
  authoring:
    model: { type: python, path: dryv/contracts, entrypoint: main.py }
destinations: {}
authoring:
  source: { $ref: '#/sources/authoring/model' }
""",
                ),
            ]
        )
    )


class EnvironmentOrchestrationTests(unittest.TestCase):
    def test_api_orchestrates_environment_until_engine_is_ready(self) -> None:
        async def run() -> tuple[PrepareResult, list[str]]:
            client = FixtureEnvironmentClient()
            orchestrator = EnvironmentOrchestrator(PreparationEngine(), client)
            request = PrepareRequest(
                request_id="prepare-1",
                project=_project(),
                environment=EnvironmentReport(
                    session_id="session-1",
                    build_id="build-1",
                    capabilities=EnvironmentCapabilities(
                        operations=[
                            "package.inspect",
                            "package.install",
                            "provider.ensure",
                        ]
                    ),
                ),
            )
            result = await orchestrator.prepare(request)
            return result, client.operations

        result, operations = asyncio.run(run())

        self.assertEqual(result.state, "ready")
        self.assertIsNotNone(result.authoring)
        self.assertEqual(
            operations,
            ["package.inspect", "package.install", "provider.ensure"],
        )


if __name__ == "__main__":
    unittest.main()
