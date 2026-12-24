"""Inspect selected packs without rendering or applying their output."""

import asyncio

from dryv.engine.contracts.engine import ValidateRequest, ValidationResult
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.render_artifact import template_failure
from dryv.engine.modules.generation.rendering import RendererPort
from dryv.engine.modules.generation.templates import (
    TemplatePreparationError,
    TemplatePreparationService,
)


async def validate_packs(
    request: ValidateRequest,
    validation: ValidationResult,
    templates: TemplatePreparationService,
    renderer: RendererPort | None,
) -> ValidationResult:
    plan = await asyncio.to_thread(plan_project, request.project)
    diagnostics = [*validation.diagnostics, *plan.diagnostics]
    if plan.success and renderer is not None:
        for artifact in plan.artifacts:
            if artifact.mode != "rendered":
                continue
            try:
                await templates.prepare(request.project, plan, artifact, renderer)
            except TemplatePreparationError as exc:
                failure = template_failure(artifact, exc)
                if failure not in diagnostics:
                    diagnostics.append(failure)
    return ValidationResult(
        request_id=request.request_id,
        valid=plan.success and not any(item.severity == "error" for item in diagnostics),
        diagnostics=diagnostics,
    )
