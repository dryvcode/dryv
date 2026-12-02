"""Typed template upload contracts."""

from __future__ import annotations

from dataclasses import dataclass


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


@dataclass(frozen=True, slots=True)
class TemplatePut:
    template_id: str
    content: str

    def __post_init__(self) -> None:
        _require_text(self.template_id, "template_id")


@dataclass(frozen=True, slots=True)
class TemplateReady:
    template_id: str

    def __post_init__(self) -> None:
        _require_text(self.template_id, "template_id")
