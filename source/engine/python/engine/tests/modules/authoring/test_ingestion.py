from __future__ import annotations

import hashlib
import json

import pytest

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION
from dryv.engine.contracts.semantic import StringProperty
from dryv.engine.modules.authoring import AuthoringIngestionError, AuthoringIngestionManager
from dryv.engine.modules.authoring.provenance import AuthoringSourceLocation, located


def _frames(
    *,
    session_id: str = "session-1",
    digest_override: str | None = None,
    records: list[dict[str, object]] | None = None,
) -> list[str]:
    semantic_records = records or [
        {"kind": "info", "value": {"title": "Users", "version": "1.0.0"}}
    ]
    digest = hashlib.sha256()
    digest.update(b"dryv.ir/v1alpha1\n")
    digest.update(b"users\n")
    for semantic_record in semantic_records:
        semantic_digest_record = {
            "kind": semantic_record["kind"],
            "value": semantic_record["value"],
        }
        if "name" in semantic_record:
            semantic_digest_record["name"] = semantic_record["name"]
        digest.update(
            json.dumps(
                semantic_digest_record,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        digest.update(b"\n")
    completion = digest_override or f"sha256:{digest.hexdigest()}"
    messages = [
        {
            "type": "provider-hello",
            "compiler_id": "dryv.python",
            "compiler_version": "0.1.0",
            "author_version": "0.1.0",
            "author_compatibility": ">=0.1,<0.2",
            "author_representation": "dryv.author.python/v1alpha1",
            "protocol_versions": [AUTHORING_PROTOCOL_VERSION],
            "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        },
        {
            "type": "begin",
            "session_id": session_id,
            "protocol_version": AUTHORING_PROTOCOL_VERSION,
            "runtime_ir_version": "dryv.ir/v1alpha1",
            "document_key": "users",
            "author_version": "0.1.0",
            "compiler_version": "0.1.0",
            "author_representation": "dryv.author.python/v1alpha1",
        },
        {"type": "batch", "session_id": session_id, "seq": 1, "items": semantic_records},
        {
            "type": "end",
            "session_id": session_id,
            "seq": 2,
            "item_count": len(semantic_records),
            "digest": completion,
        },
    ]
    return [json.dumps(message, separators=(",", ":")) for message in messages]


def test_authoring_ingestion_reconstructs_canonical_ir() -> None:
    manager = AuthoringIngestionManager()
    for frame in _frames():
        manager.ingest_frame("session-1", "build-1", frame)

    completion = manager.finalize("session-1", "build-1")

    assert completion.completed is True
    assert completion.item_count == 1
    assert completion.document.key == "users"
    assert completion.document.info.title == "Users"
    assert manager.take_document("session-1", "build-1") == completion.document


def test_authoring_ingestion_retains_source_provenance_outside_semantic_digest() -> None:
    records: list[dict[str, object]] = [
        {
            "kind": "info",
            "value": {"title": "Users", "version": "1.0.0"},
            "source": {"path": "author.py", "line": 1, "column": 1},
        },
        {
            "kind": "schema",
            "name": "users.User",
            "value": {"group": {"$ref": "#/groups/users"}},
            "source": {"path": "users.py", "line": 12, "column": 5},
        },
        {"kind": "group", "name": "users", "value": {}},
    ]
    without_source = [
        {key: value for key, value in record.items() if key != "source"} for record in records
    ]

    sourced = AuthoringIngestionManager()
    for frame in _frames(records=records):
        sourced.ingest_frame("session-1", "build-1", frame)
    plain = AuthoringIngestionManager()
    for frame in _frames(session_id="session-2", records=without_source):
        plain.ingest_frame("session-2", "build-1", frame)

    sourced_completion = sourced.finalize("session-1", "build-1")
    plain_completion = plain.finalize("session-2", "build-1")

    assert sourced_completion.digest == plain_completion.digest
    assert sourced_completion.document == plain_completion.document
    assert sourced_completion.source_provenance["#/info"].path == "author.py"
    assert sourced_completion.source_provenance["#/schemas/users.User"].line == 12


def test_authoring_ingestion_reconstructs_owned_behavior_and_interaction() -> None:
    records: list[dict[str, object]] = [
        {"kind": "info", "value": {"title": "Users", "version": "1.0.0"}},
        {
            "kind": "group",
            "name": "users",
            "value": {},
        },
        {
            "kind": "property-primitive",
            "name": "users.Email",
            "value": {
                "group": {"$ref": "#/groups/users"},
                "type": "string",
                "kind": "format",
                "format": "email",
            },
        },
        {
            "kind": "schema",
            "name": "users.User",
            "value": {
                "group": {"$ref": "#/groups/users"},
                "feature": {"$ref": "#/features/users.Users"},
                "fields": {
                    "email": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/users.Email",
                    }
                },
            },
        },
        {
            "kind": "operation",
            "name": "users.ListUsers",
            "value": {
                "group": {"$ref": "#/groups/users"},
                "feature": {"$ref": "#/features/users.Users"},
                "role": "list",
                "output": {"value": {"$ref": "#/schemas/users.User"}},
                "facets": {
                    "http": {
                        "method": "GET",
                        "path": "/users",
                        "outputs": [
                            {
                                "port": {
                                    "$ref": "#/operations/users.ListUsers",
                                    "direction": "output",
                                },
                                "response": {"status": 200},
                            }
                        ],
                    }
                },
            },
        },
        {
            "kind": "surface",
            "name": "users.Web",
            "value": {"kind": "web", "group": {"$ref": "#/groups/users"}},
        },
        {
            "kind": "view",
            "name": "users.Users",
            "value": {
                "group": {"$ref": "#/groups/users"},
                "feature": {"$ref": "#/features/users.Users"},
                "context": {"email": {"$ref": "#/properties/primitives/users.Email"}},
                "parts": {
                    "list": {
                        "kind": "present",
                        "source": {
                            "port": {
                                "$ref": "#/operations/users.ListUsers",
                                "direction": "output",
                            }
                        },
                    }
                },
                "presentations": {"web": {"surface": {"$ref": "#/surfaces/users.Web"}}},
            },
        },
        {
            "kind": "feature",
            "name": "users.Users",
            "value": {
                "group": {"$ref": "#/groups/users"},
            },
        },
        {
            "kind": "application",
            "name": "UsersApp",
            "value": {
                "groups": [{"$ref": "#/groups/users"}],
                "surfaces": [{"$ref": "#/surfaces/users.Web"}],
            },
        },
    ]
    manager = AuthoringIngestionManager()
    for frame in _frames(records=records):
        manager.ingest_frame("session-1", "build-1", frame)

    completion = manager.finalize("session-1", "build-1")
    email = completion.document.properties.primitives["users.Email"]
    operation = completion.document.operations["users.ListUsers"]
    view = completion.document.views["users.Users"]

    assert isinstance(email, StringProperty)
    assert email.format == "email"
    assert operation.output is not None
    assert operation.output.value.ref == "#/schemas/users.User"
    assert operation.facets.http is not None
    assert view.parts["list"].kind == "present"
    assert view.presentations["web"].surface.ref == "#/surfaces/users.Web"
    assert operation.feature is not None
    assert operation.feature.ref == "#/features/users.Users"
    assert completion.document.features["users.Users"].group.ref == "#/groups/users"
    assert completion.document.applications["UsersApp"].groups[0].ref == "#/groups/users"


def test_invalid_record_names_the_authored_location() -> None:
    record: dict[str, object] = {
        "kind": "property-temporal",
        "name": "shop.At",
        "value": {"group": {"$ref": "#/groups/shop"}, "kind": "instant"},
        "source": {"path": "/p/author.py", "line": 7},
    }
    hello, begin, batch, _ = _frames(records=[record])
    manager = AuthoringIngestionManager()
    manager.ingest_frame("session-1", "build-1", hello)
    manager.ingest_frame("session-1", "build-1", begin)

    with pytest.raises(AuthoringIngestionError, match=r"(?s)/p/author\.py:7: .*require precision"):
        manager.ingest_frame("session-1", "build-1", batch)


def test_authoring_ingestion_rejects_old_primitive_shape() -> None:
    records: list[dict[str, object]] = [
        {"kind": "info", "value": {"title": "Users", "version": "1.0.0"}},
        {
            "kind": "property-primitive",
            "name": "email",
            "value": {"type": "string", "format": "email"},
        },
    ]
    manager = AuthoringIngestionManager()
    frames = _frames(records=records)
    manager.ingest_frame("session-1", "build-1", frames[0])
    manager.ingest_frame("session-1", "build-1", frames[1])
    with pytest.raises(
        AuthoringIngestionError, match="invalid canonical property-primitive record"
    ):
        manager.ingest_frame("session-1", "build-1", frames[2])


@pytest.mark.parametrize("kind", ["source", "storage", "exposure", "presentation"])
def test_authoring_ingestion_rejects_removed_root_record_kinds(kind: str) -> None:
    records: list[dict[str, object]] = [
        {"kind": "info", "value": {"title": "Users", "version": "1.0.0"}},
        {"kind": kind, "name": "legacy", "value": {}},
    ]
    manager = AuthoringIngestionManager()
    frames = _frames(records=records)
    manager.ingest_frame("session-1", "build-1", frames[0])
    manager.ingest_frame("session-1", "build-1", frames[1])
    with pytest.raises(AuthoringIngestionError, match="unsupported canonical record kind"):
        manager.ingest_frame("session-1", "build-1", frames[2])


def test_authoring_ingestion_rejects_digest_mismatch() -> None:
    manager = AuthoringIngestionManager()
    frames = _frames(digest_override="sha256:deadbeef")
    for frame in frames[:-1]:
        manager.ingest_frame("session-1", "build-1", frame)
    with pytest.raises(AuthoringIngestionError, match="digest mismatch"):
        manager.ingest_frame("session-1", "build-1", frames[-1])


def test_authoring_ingestion_rejects_out_of_order_batch() -> None:
    frames = _frames()
    batch = json.loads(frames[2])
    batch["seq"] = 2
    manager = AuthoringIngestionManager()
    manager.ingest_frame("session-1", "build-1", frames[0])
    manager.ingest_frame("session-1", "build-1", frames[1])
    with pytest.raises(AuthoringIngestionError, match="sequence mismatch"):
        manager.ingest_frame("session-1", "build-1", json.dumps(batch))


def test_completed_builds_count_toward_retained_session_bound() -> None:
    manager = AuthoringIngestionManager(max_sessions=1)
    for frame in _frames(session_id="session-1"):
        manager.ingest_frame("session-1", "build-1", frame)
    manager.finalize("session-1", "build-1")

    with pytest.raises(AuthoringIngestionError, match="too many retained"):
        manager.ingest_frame("session-2", "build-2", _frames(session_id="session-2")[0])

    manager.cancel("session-1", "build-1")
    manager.ingest_frame("session-2", "build-2", _frames(session_id="session-2")[0])


@pytest.mark.parametrize(
    "path",
    ("operations.daemon.status.feature", "#/operations/daemon.status/facets/rpc"),
)
def test_validation_paths_carry_the_authored_location(path: str) -> None:
    locations = {
        "#/operations/daemon.status": AuthoringSourceLocation(path="/p/author.py", line=14),
        "#/operations/daemon": AuthoringSourceLocation(path="/p/other.py", line=1),
    }

    assert located(
        path, {"#/operations/daemon.status": locations["#/operations/daemon.status"]}
    ) == (f"/p/author.py:14: {path}")
    assert located(path, locations).startswith("/p/author.py:14: ")
    assert located("info.title", locations) == "info.title"
