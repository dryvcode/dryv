from __future__ import annotations

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION
from dryv.engine.contracts.engine import (
    AuthorDeveloperRequest,
    AuthorDeveloperResult,
    AuthorDeveloperTestResult,
    Diagnostic,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.loading import (
    AuthorManifestValidationError,
    loads_author_manifest,
)
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario

_RUNTIME_IR_VERSION = "dryv.ir/v1alpha1"


def _diagnostic(code: str, message: str) -> Diagnostic:
    return Diagnostic(severity="error", code=code, message=message, source="authoring")


def validate_author_developer(request: AuthorDeveloperRequest) -> AuthorDeveloperResult:
    try:
        manifest = loads_author_manifest(request.manifest)
    except AuthorManifestValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.validation_error.errors()
        )
        return AuthorDeveloperResult(
            request_id=request.request_id,
            valid=False,
            diagnostics=[
                _diagnostic(
                    "author.manifest.invalid",
                    details or str(exc),
                )
            ],
        )
    except Exception as exc:
        return AuthorDeveloperResult(
            request_id=request.request_id,
            valid=False,
            diagnostics=[_diagnostic("author.manifest.invalid", str(exc))],
        )

    diagnostics: list[Diagnostic] = []
    if AUTHORING_PROTOCOL_VERSION not in manifest.protocol.versions:
        diagnostics.append(
            _diagnostic(
                "author.protocol.unsupported",
                (
                    f"manifest does not advertise supported Authoring Protocol "
                    f"{AUTHORING_PROTOCOL_VERSION!r}"
                ),
            )
        )
    if _RUNTIME_IR_VERSION not in manifest.runtime_ir.emits:
        diagnostics.append(
            _diagnostic(
                "author.runtime_ir.unsupported",
                f"manifest does not emit supported Runtime IR {_RUNTIME_IR_VERSION!r}",
            )
        )

    return AuthorDeveloperResult(
        request_id=request.request_id,
        valid=not diagnostics,
        author_id=manifest.id,
        version=manifest.version,
        manifest_version=manifest.manifest_version,
        language=manifest.language.id,
        language_extensions=list(manifest.language.extensions),
        author_ecosystem=manifest.author.ecosystem,
        author_package=manifest.author.package,
        author_version_range=manifest.author.versions.supported,
        compiler_ecosystem=manifest.compiler.ecosystem,
        compiler_package=manifest.compiler.package,
        compiler_version=manifest.compiler.version,
        compiler_executable=manifest.compiler.executable,
        compiler_author_compatibility=manifest.compiler.author_compatibility,
        authoring_protocol_versions=list(manifest.protocol.versions),
        runtime_ir_versions=list(manifest.runtime_ir.emits),
        execution_transport=manifest.execution.transport,
        execution_framing=manifest.execution.framing,
        project_runtime_required=manifest.project_runtime.required,
        project_runtime_discovery=manifest.project_runtime.discovery,
        streaming=manifest.capabilities.streaming,
        batching=manifest.capabilities.batching,
        source_locations=manifest.capabilities.source_locations,
        diagnostics=diagnostics,
    )


def evaluate_author_developer_ir(
    request_id: str,
    document: DryvIR,
    *,
    scenario: str = "complete",
) -> AuthorDeveloperTestResult:
    expected = load_canonical_ir_scenario(scenario).ir
    expected_digest = semantic_ir_digest(expected)
    actual_digest = semantic_ir_digest(document)
    diagnostics: list[Diagnostic] = []
    if actual_digest != expected_digest:
        diagnostics.append(
            _diagnostic(
                "author.conformance.semantic_mismatch",
                (
                    f"compiled Runtime IR does not match canonical scenario {scenario!r}: "
                    f"expected {expected_digest}, received {actual_digest}"
                ),
            )
        )
    return AuthorDeveloperTestResult(
        request_id=request_id,
        valid=not diagnostics,
        scenario=scenario,
        expected_digest=expected_digest,
        actual_digest=actual_digest,
        diagnostics=diagnostics,
    )
