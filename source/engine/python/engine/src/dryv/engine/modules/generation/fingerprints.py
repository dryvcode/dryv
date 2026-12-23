from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator

from pydantic import BaseModel

from dryv.engine.contracts.engine import SemanticRecordFingerprint
from dryv.engine.contracts.generation.delivery import ContractFact
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.schemas import Schema
from dryv.engine.work_counters import DIGEST_COMPUTE, count


def digest_value(value: object) -> str:
    count(DIGEST_COMPUTE)
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(content.encode()).hexdigest()


def semantic_record_fingerprints(
    ir: DryvIR, source: str | None = None
) -> list[SemanticRecordFingerprint]:
    from dryv.engine.modules.generation.planning.selection import build_semantic_indexes

    fingerprints: list[SemanticRecordFingerprint] = [
        SemanticRecordFingerprint(
            kind="info",
            source=source,
            ref="#/info",
            digest=digest_value(ir.info.model_dump(mode="json", by_alias=True)),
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
                digest=digest_value(payload),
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
                    digest=digest_value(metadata_value.model_dump(mode="json", by_alias=True)),
                )
            )
    return sorted(fingerprints, key=lambda item: (item.kind, item.ref))


def contract_facts(ir: DryvIR, operation: str, *, client: bool) -> list[ContractFact]:
    """Follow typed references, including definitions that aren't template subjects.

    Traversal is cycle safe. Do not traverse unrelated sibling declarations. The
    client sees query semantics and wire constraints but no physical indexes.
    """

    def references(value: object) -> Iterator[str]:
        if isinstance(value, BaseModel):
            ref = getattr(value, "ref", None)
            if isinstance(ref, str) and ref.startswith("#/"):
                yield ref
            for field in type(value).model_fields:
                yield from references(getattr(value, field))
        elif isinstance(value, dict):
            for item in value.values():
                yield from references(item)
        elif isinstance(value, (tuple, list)):
            for item in value:
                yield from references(item)

    facts: dict[str, str] = {}
    pending = [operation]
    while pending:
        ref = pending.pop()
        if ref in facts:
            continue
        value: object = ir
        for segment in ref.removeprefix("#/").split("/"):
            if isinstance(value, BaseModel) and segment in type(value).model_fields:
                value = getattr(value, segment)
            elif isinstance(value, dict):
                value = value.get(segment)
            else:
                value = None
                break
        if not isinstance(value, BaseModel):
            # Local port and nested paths are already part of their declaration.
            continue
        if client and isinstance(value, Schema) and value.facets and value.facets.storage:
            value = value.model_copy(
                update={"facets": value.facets.model_copy(update={"storage": None})}
            )
        facts[ref] = digest_value(value.model_dump(mode="json", by_alias=True, exclude_none=True))
        pending.extend(references(value))
        if isinstance(value, Schema) and value.from_query:
            pending.extend(
                f"#/schemas/{key}"
                for key, item in ir.schemas.items()
                if item.from_query
                and item.from_query.query == value.from_query.query
                and item.from_query.selection_path[:-1] == value.from_query.selection_path
                and item.from_query.selection_path
            )
    return [ContractFact(ref=key, digest=facts[key]) for key in sorted(facts)]
