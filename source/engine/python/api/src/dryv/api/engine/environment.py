from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from dryv.engine.contracts.engine import (
    BinaryFile,
    EngineProject,
    PrepareRequest,
    PrepareResult,
    TextFile,
    VirtualWorkspace,
)
from dryv.engine.contracts.engine.environment import (
    EnvironmentBinaryResource,
    EnvironmentReport,
    EnvironmentRequest,
    EnvironmentResponse,
    EnvironmentSuccessResult,
    EnvironmentTextResource,
    ExecutableResolveResult,
    ExecutableVersionResult,
    PackageInspectResult,
    PackageInstallResult,
    ProviderEnsureResult,
    ResourceReadResult,
)


@runtime_checkable
class PreparationEnginePort(Protocol):
    async def prepare(self, request: PrepareRequest) -> PrepareResult:
        """Return the next Dryv-owned environment requirements or a ready/blocked result."""
        ...


@runtime_checkable
class EnvironmentClientPort(Protocol):
    async def execute(self, request: EnvironmentRequest) -> EnvironmentResponse:
        """Fulfill one generic environment request without interpreting Dryv semantics."""
        ...


class EnvironmentOrchestrationError(RuntimeError):
    """Raised when environment fulfillment cannot safely continue."""


def _report_with_result(
    report: EnvironmentReport,
    result: EnvironmentSuccessResult,
) -> EnvironmentReport:
    packages = list(report.packages)
    executables = list(report.executables)
    providers = list(report.providers)

    if isinstance(result, (PackageInspectResult, PackageInstallResult)):
        packages = [
            fact
            for fact in packages
            if not (
                fact.ecosystem == result.fact.ecosystem
                and fact.package == result.fact.package
                and fact.scope == result.fact.scope
                and fact.version_constraint == result.fact.version_constraint
            )
        ]
        packages.append(result.fact)
    elif isinstance(result, (ExecutableResolveResult, ExecutableVersionResult)):
        executables = [fact for fact in executables if fact.executable != result.fact.executable]
        executables.append(result.fact)
    elif isinstance(result, ProviderEnsureResult):
        providers = [
            fact
            for fact in providers
            if not (
                fact.kind == result.fact.kind
                and fact.implementation == result.fact.implementation
                and fact.version == result.fact.version
            )
        ]
        providers.append(result.fact)

    return EnvironmentReport(
        session_id=report.session_id,
        build_id=report.build_id,
        capabilities=report.capabilities,
        packages=packages,
        executables=executables,
        providers=providers,
    )


def _project_with_resource(project: EngineProject, result: ResourceReadResult) -> EngineProject:
    files = list(project.workspace.files)
    if any(resource.path == result.resource.path for resource in files):
        raise EnvironmentOrchestrationError(
            f"resource.read returned duplicate workspace path '{result.resource.path}'"
        )
    resource = result.resource
    if isinstance(resource, EnvironmentTextResource):
        files.append(TextFile(path=resource.path, content=resource.content))
    else:
        assert isinstance(resource, EnvironmentBinaryResource)
        files.append(BinaryFile(path=resource.path, content=resource.content))
    return EngineProject(
        entrypoint=project.entrypoint,
        workspace=VirtualWorkspace(files=files),
    )


def _validate_response(request: EnvironmentRequest, response: EnvironmentResponse) -> None:
    if response.session_id != request.session_id:
        raise EnvironmentOrchestrationError("environment response returned a different sessionId")
    if response.build_id != request.build_id:
        raise EnvironmentOrchestrationError("environment response returned a different buildId")
    if response.request_id != request.request_id:
        raise EnvironmentOrchestrationError("environment response returned a different requestId")
    if response.failure is not None:
        if response.failure.operation != request.requirement.operation:
            raise EnvironmentOrchestrationError(
                "environment failure operation does not match the requested operation"
            )
        raise EnvironmentOrchestrationError(
            f"environment {response.failure.status}: {response.failure.message}"
        )
    if response.result is None:
        raise EnvironmentOrchestrationError("environment response did not contain a result")
    if response.result.operation != request.requirement.operation:
        raise EnvironmentOrchestrationError(
            "environment result operation does not match the requested operation"
        )


@dataclass(slots=True)
class EnvironmentOrchestrator:
    engine: PreparationEnginePort
    client: EnvironmentClientPort
    max_steps: int = 32

    async def prepare(self, request: PrepareRequest) -> PrepareResult:
        current = request

        for sequence in range(self.max_steps):
            result = await self.engine.prepare(current)
            if result.request_id != current.request_id:
                raise EnvironmentOrchestrationError(
                    "engine preparation result returned a different request_id"
                )
            if result.state != "needs_environment":
                return result
            if len(result.requirements) != 1:
                raise EnvironmentOrchestrationError(
                    "initial environment orchestration requires exactly one next requirement"
                )

            requirement = result.requirements[0]
            environment_request = EnvironmentRequest(
                session_id=current.environment.session_id,
                build_id=current.environment.build_id,
                request_id=f"{current.request_id}:environment:{sequence + 1:04d}",
                requirement=requirement,
            )
            response = await self.client.execute(environment_request)
            _validate_response(environment_request, response)
            environment_result = response.result
            if environment_result is None:
                raise EnvironmentOrchestrationError("environment response did not contain a result")

            project = current.project
            if isinstance(environment_result, ResourceReadResult):
                project = _project_with_resource(project, environment_result)

            report = _report_with_result(current.environment, environment_result)
            current = PrepareRequest(
                request_id=current.request_id,
                project=project,
                environment=report,
            )

        raise EnvironmentOrchestrationError(
            f"environment preparation exceeded {self.max_steps} orchestration steps"
        )
