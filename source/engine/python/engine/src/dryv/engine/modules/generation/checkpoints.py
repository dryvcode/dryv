from __future__ import annotations

from dryv.engine.contracts.engine import ChangeAnalysis, GenerationEvidence
from dryv.engine.contracts.generation.checkpoints import CheckpointComparisonInput
from dryv.engine.modules.generation.change_analysis import analyze_generation_change


def compare_checkpoints(request: CheckpointComparisonInput) -> ChangeAnalysis:
    paths = set(request.paths)
    sources = set(request.sources)

    def selected(evidence: GenerationEvidence) -> GenerationEvidence:
        trace = evidence.trace
        return evidence.model_copy(
            update={
                "artifacts": [
                    artifact
                    for artifact in evidence.artifacts
                    if not paths or artifact.path in paths
                ],
                "trace": trace.model_copy(
                    update={
                        "artifacts": [
                            artifact
                            for artifact in trace.artifacts
                            if not paths or artifact.path in paths
                        ],
                        "semantic_records": [
                            item
                            for item in trace.semantic_records
                            if not sources or item.source in sources
                        ],
                    }
                ),
            }
        )

    previous = selected(request.previous)
    current = selected(request.current)
    return analyze_generation_change(previous.trace, current.trace, previous, current)
