from __future__ import annotations

import hashlib
import json

from dryv.modules.generation.context.projection import ContextProjectionResult
from dryv.modules.generation.planning.models import PlannedFileArtifact
from dryv.modules.generation.templates.preparation import PreparedTemplateAnalysis


def _stable_digest(value: object) -> str:
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}"


def render_cache_key(
    artifact: PlannedFileArtifact,
    prepared: PreparedTemplateAnalysis,
    projection: ContextProjectionResult,
) -> str:
    return _stable_digest(
        {
            "artifact": artifact.to_public().model_dump(mode="json", by_alias=True),
            "snapshot": prepared.snapshot.model_dump(mode="json", by_alias=True),
            "requirements": prepared.analysis.requirements.model_dump(mode="json", by_alias=True),
            "context": projection.context.model_dump(mode="json"),
        }
    )
