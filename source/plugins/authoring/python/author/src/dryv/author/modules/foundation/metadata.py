"""Normalize author metadata vocabulary without changing its canonical meaning."""

from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.contracts.foundation.common import ExplanationKind as WireExplanationKind
from dryv.author.contracts.foundation.metadata import ExplanationKind, KindChoice


def explanation_kind(value: KindChoice) -> WireExplanationKind:
    try:
        normalized = ExplanationKind(value)
    except ValueError as exc:
        raise AuthoringError("Invalid explanation kind") from exc
    return normalized.value
