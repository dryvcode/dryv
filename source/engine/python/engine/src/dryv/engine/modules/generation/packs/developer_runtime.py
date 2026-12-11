from __future__ import annotations

import base64

from dryv.engine.contracts.engine import (
    Diagnostic,
    GeneratedBinaryArtifact,
    GeneratedTextArtifact,
    GenerateRequest,
    GenerationResult,
    PackDeveloperArtifact,
    PackDeveloperRequest,
    PackDeveloperResult,
    PackDeveloperTestResult,
)
from dryv.engine.modules.generation.context.projection import (
    ContextProjectionError,
    DemandDrivenContextProjector,
)
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.rendering import RendererPort
from dryv.engine.modules.generation.templates import (
    TemplatePreparationError,
    TemplatePreparationService,
)

from .developer import prepare_pack_developer_project


def _diagnostic(code: str, message: str, *, source: str = "engine") -> Diagnostic:
    return Diagnostic(severity="error", code=code, message=message, source=source)


class PackDeveloperRuntimeMixin:
    """Standalone pack validation and proof through the normal Engine lifecycle."""

    _renderer: RendererPort | None
    _templates: TemplatePreparationService
    _contexts: DemandDrivenContextProjector

    async def generate(self, request: GenerateRequest) -> GenerationResult:
        raise NotImplementedError

    async def validate_pack(self, request: PackDeveloperRequest) -> PackDeveloperResult:
        validation, project = prepare_pack_developer_project(request)
        if not validation.valid or project is None:
            return validation

        plan = plan_project(project)
        rendered = [artifact for artifact in plan.artifacts if artifact.mode == "rendered"]
        if not rendered:
            return validation
        renderer = self._renderer
        if renderer is None:
            return validation.model_copy(
                update={
                    "valid": False,
                    "diagnostics": [
                        *validation.diagnostics,
                        _diagnostic(
                            "pack.renderer_unavailable",
                            "rendered pack resources require a configured Template Server",
                            source="pack",
                        ),
                    ],
                }
            )

        diagnostics = list(validation.diagnostics)
        for artifact in rendered:
            try:
                prepared = await self._templates.prepare(project, plan, artifact, renderer)
                self._contexts.project_with_evidence(
                    project,
                    plan,
                    artifact,
                    prepared.requirements,
                )
            except TemplatePreparationError as exc:
                diagnostics.append(_diagnostic(exc.code, str(exc), source="pack"))
            except ContextProjectionError as exc:
                diagnostics.append(_diagnostic(exc.code, str(exc), source="pack"))
            except Exception as exc:
                diagnostics.append(
                    _diagnostic(
                        "pack.template_analysis_failed",
                        str(exc) or type(exc).__name__,
                        source="pack",
                    )
                )

        return validation.model_copy(
            update={
                "valid": not any(item.severity == "error" for item in diagnostics),
                "diagnostics": diagnostics,
            }
        )

    async def test_pack(self, request: PackDeveloperRequest) -> PackDeveloperTestResult:
        validation, project = prepare_pack_developer_project(request)
        if not validation.valid or project is None:
            return PackDeveloperTestResult(
                **validation.model_dump(),
                generated_artifact_count=0,
                resolved_action_count=0,
            )
        generated = await self.generate(
            GenerateRequest(request_id=f"{request.request_id}:generate", project=project)
        )
        candidate_artifacts = [item for item in generated.artifacts if item.pack == "candidate"]
        candidate_actions = [item for item in generated.actions if "candidate" in item.origins]
        artifacts: list[PackDeveloperArtifact] = []
        for item in candidate_artifacts:
            if isinstance(item, GeneratedTextArtifact):
                artifacts.append(
                    PackDeveloperArtifact(
                        id=item.id,
                        path=item.path,
                        kind="text",
                        ownership=item.ownership,
                        content=item.content,
                        encoding="text",
                        pack=item.pack,
                        artifact=item.artifact,
                        role=item.role,
                    )
                )
            elif isinstance(item, GeneratedBinaryArtifact):
                artifacts.append(
                    PackDeveloperArtifact(
                        id=item.id,
                        path=item.path,
                        kind="binary",
                        ownership=item.ownership,
                        content=base64.b64encode(item.content).decode("ascii"),
                        encoding="base64",
                        pack=item.pack,
                        artifact=item.artifact,
                        role=item.role,
                    )
                )
        return PackDeveloperTestResult(
            **validation.model_dump(exclude={"valid", "diagnostics"}),
            valid=generated.success,
            diagnostics=list(generated.diagnostics),
            generated_artifact_count=len(artifacts),
            resolved_action_count=len(candidate_actions),
            artifacts=artifacts,
            actions=candidate_actions,
        )
