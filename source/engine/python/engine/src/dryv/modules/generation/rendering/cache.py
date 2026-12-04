from __future__ import annotations

import hashlib
import json

from dryv.modules.generation.context.projection import ContextProjectionResult
from dryv.modules.generation.planning.models import PlannedFileArtifact
from dryv.modules.generation.templates.preparation import PreparedTemplateAnalysis
from dryv.modules.generation.tracing import requirements_digest


def _stable_digest(value: object) -> str:
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}"


def render_cache_key(
    artifact: PlannedFileArtifact,
    prepared: PreparedTemplateAnalysis,
    projection: ContextProjectionResult,
) -> str:
    # The snapshot and requirements are shared by the artifacts of a template, so their digests are kept per
    # object; the context digest is also the one the generation trace records.
    return _stable_digest(
        {
            "artifact": artifact.to_public().model_dump(mode="json", by_alias=True),
            "snapshot": prepared.snapshot.identity.digest,
            "requirements": requirements_digest(prepared.analysis.requirements),
            "context": projection.context_digest(),
        }
    )
