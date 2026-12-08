from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.lock import DryvLock

DIGEST = "sha256:" + ("a" * 64)


def test_dryv_lock_matches_resolution_schema_shape() -> None:
    lock = DryvLock.model_validate(
        {
            "version": "dryv.lock/v1alpha1",
            "root": {"kind": "project", "configDigest": DIGEST},
            "environment": {
                "tools": {
                    "python": {
                        "candidate": "uv",
                        "command": ["uv", "run"],
                        "version": "0.9.0",
                        "requirements": {"env": ["VIRTUAL_ENV"]},
                    }
                }
            },
            "packs": {
                "api": {
                    "source": {
                        "type": "git",
                        "identity": "dryvcode/packs",
                        "revision": "develop",
                        "digest": DIGEST,
                    },
                    "packDigest": DIGEST,
                    "pipelineDigest": DIGEST,
                }
            },
        }
    )

    assert lock.root.config_digest == DIGEST
    assert lock.environment is not None
    assert lock.environment.tools["python"].requirements is not None
    assert lock.environment.tools["python"].requirements.env == ["VIRTUAL_ENV"]
    assert lock.packs["api"].pack_digest == DIGEST
    assert lock.model_dump(by_alias=True)["packs"]["api"]["packDigest"] == DIGEST


def test_dryv_lock_rejects_generation_history_fields() -> None:
    with pytest.raises(ValidationError):
        DryvLock.model_validate(
            {
                "version": "dryv.lock/v1alpha1",
                "root": {"kind": "project", "configDigest": DIGEST},
                "managed_files": {"src/user.ts": DIGEST},
            }
        )


def test_dryv_lock_records_a_digest_per_authoring_source() -> None:
    lock = DryvLock.model_validate(
        {
            "version": "dryv.lock/v1alpha1",
            "root": {"kind": "project", "configDigest": DIGEST},
            "authoring": {
                "api": {"irDigest": DIGEST},
                "database": {"irDigest": DIGEST},
            },
        }
    )

    assert lock.authoring["api"].ir_digest == DIGEST
    assert lock.model_dump(by_alias=True)["authoring"]["database"]["irDigest"] == DIGEST
