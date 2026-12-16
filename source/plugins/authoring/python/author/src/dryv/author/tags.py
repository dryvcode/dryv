"""Helper tags: a tag is still a string, so `"billing"` is allowed beside these."""

PUBLIC = "public"
INTERNAL = "internal"
PRIVATE = "private"

STABLE = "stable"
EXPERIMENTAL = "experimental"
DEPRECATED = "deprecated"

SENSITIVE = "sensitive"
PII = "pii"
AUDITED = "audited"
ENCRYPTED = "encrypted"

READONLY = "readonly"
IDEMPOTENT = "idempotent"
CACHEABLE = "cacheable"
SLOW = "slow"

ADMIN = "admin"
STAFF = "staff"
ANONYMOUS = "anonymous"

__all__ = [
    "ADMIN",
    "ANONYMOUS",
    "AUDITED",
    "CACHEABLE",
    "DEPRECATED",
    "ENCRYPTED",
    "EXPERIMENTAL",
    "IDEMPOTENT",
    "INTERNAL",
    "PII",
    "PRIVATE",
    "PUBLIC",
    "READONLY",
    "SENSITIVE",
    "SLOW",
    "STABLE",
    "STAFF",
]
