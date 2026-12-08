from __future__ import annotations

import hashlib
import json

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION
from dryv.engine.modules.authoring import AuthoringIngestionManager


def _encode(message: dict[str, object]) -> str:
    return json.dumps(message, separators=(",", ":"))


def test_authoring_ingestion_accepts_generic_property_definition_record() -> None:
    records: list[dict[str, object]] = [
        {
            "kind": "info",
            "value": {"title": "Generic", "version": "1"},
        },
        {"kind": "group", "name": "core", "value": {}},
        {
            "kind": "property-generic",
            "name": "Page",
            "value": {
                "group": {"$ref": "#/groups/core"},
                "kind": "definition",
                "parameters": [{"name": "T"}],
                "value": {
                    "kind": "object",
                    "fields": {
                        "items": {
                            "kind": "array",
                            "items": {"kind": "parameter", "name": "T"},
                        }
                    },
                    "required": ["items"],
                },
            },
        },
    ]
    digest = hashlib.sha256()
    digest.update(b"dryv.ir/v1alpha1\n")
    digest.update(b"generic\n")
    for record in records:
        digest.update(
            json.dumps(
                record,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        )
        digest.update(b"\n")

    frames = [
        _encode(
            {
                "type": "provider-hello",
                "protocol_versions": [AUTHORING_PROTOCOL_VERSION],
                "runtime_ir_versions": ["dryv.ir/v1alpha1"],
            }
        ),
        _encode(
            {
                "type": "begin",
                "session_id": "session-generic",
                "protocol_version": AUTHORING_PROTOCOL_VERSION,
                "runtime_ir_version": "dryv.ir/v1alpha1",
                "document_key": "generic",
            }
        ),
        _encode(
            {
                "type": "batch",
                "session_id": "session-generic",
                "seq": 1,
                "items": records,
            }
        ),
        _encode(
            {
                "type": "end",
                "session_id": "session-generic",
                "seq": 2,
                "item_count": len(records),
                "digest": f"sha256:{digest.hexdigest()}",
            }
        ),
    ]

    manager = AuthoringIngestionManager()
    for frame in frames:
        manager.ingest_frame("session-generic", "build-generic", frame)

    completion = manager.finalize("session-generic", "build-generic")

    page = completion.document.properties.generics["Page"]
    assert page.kind == "definition"
    assert page.parameters[0].name == "T"
    assert completion.completed is True
