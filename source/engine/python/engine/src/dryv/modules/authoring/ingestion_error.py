from __future__ import annotations


class AuthoringIngestionError(RuntimeError):
    """Raised when an authoring protocol stream violates Dryv invariants."""
