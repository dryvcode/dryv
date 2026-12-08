from __future__ import annotations

import hashlib
import json

from dryv.engine.modules.generation.context.projection import ContextProjectionResult
from dryv.engine.modules.generation.planning.models import PlannedFileArtifact
from dryv.engine.modules.generation.templates.preparation import PreparedTemplateAnalysis


def _stable_digest(value: object) -> str:
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"sha256:{hashlib.sha256(content.encode('utf-8')).hexdigest()}"


def render_cache_key(
    artifact: PlannedFileArtifact,
    prepared: PreparedTemplateAnalysis,
    projection: ContextProjectionResult,
) -> str:
    # What a renderer receives is the template snapshot and the context, so those two digests are the whole key
    # (the context digest is the one the generation trace records). The artifact and requirements are not part
    # of the rendered content.
    return f"{prepared.snapshot.identity.digest}|{projection.context_digest()}"
