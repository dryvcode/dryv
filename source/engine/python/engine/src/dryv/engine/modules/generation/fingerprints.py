from __future__ import annotations

import hashlib
import json

from dryv.engine.contracts.engine import SemanticRecordFingerprint
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.planning.selection import build_semantic_indexes
from dryv.engine.work_counters import DIGEST_COMPUTE, count


def _digest_value(value: object) -> str:
    count(DIGEST_COMPUTE)
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(content.encode()).hexdigest()


def semantic_record_fingerprints(
    ir: DryvIR, source: str | None = None
) -> list[SemanticRecordFingerprint]:
    fingerprints: list[SemanticRecordFingerprint] = [
        SemanticRecordFingerprint(
            kind="info",
            source=source,
            ref="#/info",
            digest=_digest_value(ir.info.model_dump(mode="json", by_alias=True)),
        )
    ]
    for item in build_semantic_indexes(ir).selection.subjects:
        value = item.item
        payload: object
        if hasattr(value, "model_dump"):
            payload = value.model_dump(mode="json", by_alias=True)
        else:
            payload = str(value)
        fingerprints.append(
            SemanticRecordFingerprint(
                kind=item.identity.subject,
                source=source,
                ref=item.identity.stable_id,
                digest=_digest_value(payload),
            )
        )
    for registry, values in (
        ("groups", ir.groups),
        ("applications", ir.applications),
        ("stores", ir.stores),
    ):
        for name, metadata_value in sorted(values.items()):
            fingerprints.append(
                SemanticRecordFingerprint(
                    kind=registry,
                    ref=f"#/{registry}/{name}",
                    source=source,
                    digest=_digest_value(metadata_value.model_dump(mode="json", by_alias=True)),
                )
            )
    return sorted(fingerprints, key=lambda item: (item.kind, item.ref))
