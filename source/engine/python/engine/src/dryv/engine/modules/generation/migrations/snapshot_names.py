from __future__ import annotations

import hashlib
import json


def content_digest(value: object) -> str:
    # Canonical transport hashing, never semantic inference.
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return "sha256:" + hashlib.sha256(encoded.encode()).hexdigest()


def constraint_name(kind: str, identity: str) -> str:
    return f"dryv_{kind}_{hashlib.sha256(identity.encode()).hexdigest()[:20]}"
