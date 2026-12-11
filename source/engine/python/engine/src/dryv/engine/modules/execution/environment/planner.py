from __future__ import annotations

from dryv.engine.contracts.authoring import (
    AUTHORING_PROTOCOL_VERSION,
    AuthoringExecutionPlan,
    AuthorManifest,
)
from dryv.engine.contracts.engine import Diagnostic, PrepareRequest, PrepareResult
from dryv.engine.contracts.engine.environment import (
    EnvironmentRequirement,
    PackageFact,
    PackageInspectRequirement,
    PackageInstallRequirement,
    ProviderEnsureRequirement,
    ProviderFact,
    ResourceReadRequirement,
)
from dryv.engine.contracts.generation.usage import AuthorSource, DryvUsage, IRSource
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.loading import (
    LoaderError,
    WorkspaceResourceNotFoundError,
    load_project_entrypoint,
    load_workspace_document,
)
from dryv.engine.modules.semantic.loading.backends import BUILTIN_BACKENDS, builtin_author_manifest

_SUPPORTED_AUTHORING_PROTOCOLS = (AUTHORING_PROTOCOL_VERSION,)
_SUPPORTED_RUNTIME_IR_VERSIONS = ("dryv.ir/v1alpha1",)


def _diagnostic(code: str, message: str, *, source: str = "environment") -> Diagnostic:
    return Diagnostic(severity="error", code=code, message=message, source=source)


def _blocked(request: PrepareRequest, diagnostic: Diagnostic) -> PrepareResult:
    return PrepareResult(
        request_id=request.request_id,
        state="blocked",
        diagnostics=[diagnostic],
    )


def _needs(
    request: PrepareRequest,
    requirement: EnvironmentRequirement,
) -> PrepareResult:
    if requirement.operation not in request.environment.capabilities.operations:
        return _blocked(
            request,
            _diagnostic(
                "environment.capability_unavailable",
                (
                    f"client environment does not advertise required operation "
                    f"'{requirement.operation}' for {requirement.reason}"
                ),
            ),
        )
    return PrepareResult(
        request_id=request.request_id,
        state="needs_environment",
        requirements=[requirement],
    )


def _select_supported(
    offered: list[str],
    supported: tuple[str, ...],
) -> str | None:
    for version in supported:
        if version in offered:
            return version
    return None


def _package_fact(
    request: PrepareRequest,
    *,
    ecosystem: str,
    package: str,
    constraint: str,
) -> PackageFact | None:
    for fact in request.environment.packages:
        if (
            fact.ecosystem == ecosystem
            and fact.package == package
            and fact.scope == "project"
            and fact.version_constraint == constraint
            and fact.satisfies_constraint is not None
        ):
            return fact
    return None


def _provider_fact(
    request: PrepareRequest,
    manifest: AuthorManifest,
    author_version: str,
) -> ProviderFact | None:
    compiler = manifest.compiler
    for fact in request.environment.providers:
        if (
            fact.kind == "authoring-compiler"
            and fact.implementation == manifest.id
            and fact.version == compiler.version
            and fact.author_version == author_version
            and fact.author_compatibility == compiler.author_compatibility
        ):
            return fact
    return None


def _prepare_ir(request: PrepareRequest, source: IRSource) -> PrepareResult:
    try:
        document = load_workspace_document(request.project.workspace, source.path)
    except WorkspaceResourceNotFoundError:
        return _needs(
            request,
            ResourceReadRequirement(
                requirement_id="runtime.ir.read",
                reason="usage selects serialized Canonical Runtime IR",
                path=source.path,
                expected_kind="text",
            ),
        )
    except LoaderError as exc:
        return _blocked(request, _diagnostic("runtime.ir.invalid", str(exc), source="runtime"))

    if not isinstance(document, DryvIR):
        return _blocked(
            request,
            _diagnostic(
                "runtime.ir.wrong_document",
                f"usage source '{source.path}' must resolve to Canonical Runtime IR",
                source="runtime",
            ),
        )

    return PrepareResult(request_id=request.request_id, state="ready")


def _load_author_manifest(
    request: PrepareRequest, source: AuthorSource
) -> AuthorManifest | PrepareResult:
    try:
        manifest = builtin_author_manifest(source.backend)
    except LoaderError as exc:
        return _blocked(
            request,
            _diagnostic("author.manifest.invalid", str(exc), source="authoring"),
        )
    if manifest is None:
        return _blocked(
            request,
            _diagnostic(
                "author.backend.unknown",
                (
                    f"usage selects unknown authoring backend '{source.backend}'; "
                    f"known backends: {', '.join(BUILTIN_BACKENDS)}"
                ),
                source="authoring",
            ),
        )
    return manifest


def _prepare_author(
    request: PrepareRequest,
    source: AuthorSource,
) -> PrepareResult:
    manifest_or_result = _load_author_manifest(request, source)
    if isinstance(manifest_or_result, PrepareResult):
        return manifest_or_result
    manifest = manifest_or_result

    protocol_version = _select_supported(
        manifest.protocol.versions,
        _SUPPORTED_AUTHORING_PROTOCOLS,
    )
    if protocol_version is None:
        return _blocked(
            request,
            _diagnostic(
                "author.protocol.incompatible",
                "selected authoring implementation has no compatible Dryv Authoring Protocol version",
                source="authoring",
            ),
        )

    runtime_ir_version = _select_supported(
        manifest.runtime_ir.emits,
        _SUPPORTED_RUNTIME_IR_VERSIONS,
    )
    if runtime_ir_version is None:
        return _blocked(
            request,
            _diagnostic(
                "author.runtime_ir.incompatible",
                "selected compiler cannot emit a Runtime IR version supported by this Engine",
                source="authoring",
            ),
        )

    author = manifest.author
    constraint = author.versions.supported
    package_fact = _package_fact(
        request,
        ecosystem=author.ecosystem,
        package=author.package,
        constraint=constraint,
    )
    if package_fact is None:
        return _needs(
            request,
            PackageInspectRequirement(
                requirement_id="author.sdk.inspect",
                reason="selected authoring implementation requires its project author SDK",
                ecosystem=author.ecosystem,
                package=author.package,
                version_constraint=constraint,
                scope="project",
                workspace=source.path,
            ),
        )

    if not package_fact.installed or package_fact.satisfies_constraint is False:
        return _needs(
            request,
            PackageInstallRequirement(
                requirement_id="author.sdk.install",
                reason="project author SDK is missing or outside the supported version range",
                ecosystem=author.ecosystem,
                package=author.package,
                version_constraint=constraint,
                scope="project",
                workspace=source.path,
            ),
        )

    if package_fact.version is None:
        return _blocked(
            request,
            _diagnostic(
                "author.sdk.version_missing",
                "client reported a compatible author SDK without its resolved version",
                source="authoring",
            ),
        )

    compiler = manifest.compiler
    provider_fact = _provider_fact(request, manifest, package_fact.version)
    if provider_fact is None:
        return _needs(
            request,
            ProviderEnsureRequirement(
                requirement_id="author.compiler.ensure",
                reason="selected authoring implementation requires a compatible compiler provider",
                kind="authoring-compiler",
                implementation=manifest.id,
                ecosystem=compiler.ecosystem,
                package=compiler.package,
                version=compiler.version,
                executable=compiler.executable,
                author_version=package_fact.version,
                author_compatibility=compiler.author_compatibility,
            ),
        )

    if not provider_fact.ready:
        return _blocked(
            request,
            _diagnostic(
                "author.compiler.unavailable",
                "client could not provide the required authoring compiler",
                source="authoring",
            ),
        )
    if provider_fact.author_compatible is not True:
        return _blocked(
            request,
            _diagnostic(
                "author.compiler.author_incompatible",
                "resolved compiler does not support the project's author SDK version",
                source="authoring",
            ),
        )

    return PrepareResult(
        request_id=request.request_id,
        state="ready",
        authoring=AuthoringExecutionPlan(
            implementation=manifest.id,
            source_boundary=source.path,
            entrypoint=source.entrypoint,
            author_ecosystem=author.ecosystem,
            author_package=author.package,
            author_version=package_fact.version,
            compiler_ecosystem=compiler.ecosystem,
            compiler_package=compiler.package,
            compiler_version=compiler.version,
            compiler_executable=provider_fact.executable,
            authoring_protocol_version=protocol_version,
            runtime_ir_version=runtime_ir_version,
        ),
    )


def prepare_project(request: PrepareRequest) -> PrepareResult:
    """Resolve Dryv-owned setup requirements without accessing the host environment."""

    try:
        entrypoint = load_project_entrypoint(request.project)
    except LoaderError as exc:
        return _blocked(
            request,
            _diagnostic("usage.invalid", str(exc), source="usage"),
        )

    if not isinstance(entrypoint, DryvUsage):
        return _blocked(
            request,
            _diagnostic(
                "usage.wrong_document",
                f"engine entrypoint '{request.project.entrypoint}' must be a dryv.usage document",
                source="usage",
            ),
        )

    active_name = entrypoint.authoring_source_name
    active_plan: AuthoringExecutionPlan | None = None
    extra_plans: dict[str, AuthoringExecutionPlan] = {}
    try:
        referenced_sources = entrypoint.referenced_authoring_sources()
    except ValueError as exc:
        return _blocked(request, _diagnostic("usage.selection.invalid", str(exc), source="usage"))
    for source_name in sorted(referenced_sources):
        source = referenced_sources[source_name]
        if isinstance(source, IRSource):
            result = _prepare_ir(request, source)
            if result.state != "ready":
                return result
            continue
        result = _prepare_author(request, source)
        if result.state != "ready":
            return result
        assert result.authoring is not None
        if source_name == active_name:
            active_plan = result.authoring
        else:
            extra_plans[source_name] = result.authoring

    return PrepareResult(
        request_id=request.request_id,
        state="ready",
        authoring=active_plan,
        authoring_sources=extra_plans,
    )
