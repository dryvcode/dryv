from __future__ import annotations

import hashlib
import json

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION
from dryv.engine.modules.authoring import AuthoringIngestionManager


def test_authoring_ingestion_reconstructs_expression_records() -> None:
    session_id = "expression-session"
    records = [
        {"kind": "info", "value": {"title": "Expressions", "version": "1"}},
        {"kind": "group", "name": "users", "value": {}},
        {
            "kind": "expression",
            "name": "users.IsActive",
            "value": {"group": {"$ref": "#/groups/users"}, "value": {"value": True}},
        },
    ]
    digest = hashlib.sha256()
    digest.update(b"dryv.ir/v1alpha1\n")
    digest.update(b"expressions\n")
    for record in records:
        digest.update(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        digest.update(b"\n")

    frames = [
        {
            "type": "provider-hello",
            "protocol_versions": [AUTHORING_PROTOCOL_VERSION],
            "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        },
        {
            "type": "begin",
            "session_id": session_id,
            "protocol_version": AUTHORING_PROTOCOL_VERSION,
            "runtime_ir_version": "dryv.ir/v1alpha1",
            "document_key": "expressions",
        },
        {
            "type": "batch",
            "session_id": session_id,
            "seq": 1,
            "items": records,
        },
        {
            "type": "end",
            "session_id": session_id,
            "seq": 2,
            "item_count": len(records),
            "digest": f"sha256:{digest.hexdigest()}",
        },
    ]

    manager = AuthoringIngestionManager()
    for frame in frames:
        manager.ingest_frame(session_id, "build", json.dumps(frame, separators=(",", ":")))
    completion = manager.finalize(session_id, "build")

    expression = completion.document.expressions["users.IsActive"]
    assert expression.model_dump(mode="json", by_alias=True, exclude_none=True) == {
        "group": {"$ref": "#/groups/users"},
        "value": {"value": True},
    }
