"""Typed per-file rendering contracts shared by every template server."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias

from dryv.api.contracts.json import JsonObject, validate_json_value


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


@dataclass(frozen=True, slots=True)
class RenderFileRequest:
    file_id: str
    template_id: str
    context: JsonObject
    configuration: JsonObject = field(default_factory=JsonObject)

    def __post_init__(self) -> None:
        _require_text(self.file_id, "file_id")
        _require_text(self.template_id, "template_id")
        validate_json_value(self.context, "context")
        validate_json_value(self.configuration, "configuration")


@dataclass(frozen=True, slots=True)
class FileStarted:
    file_id: str

    def __post_init__(self) -> None:
        _require_text(self.file_id, "file_id")


@dataclass(frozen=True, slots=True)
class FileChunk:
    file_id: str
    content: str

    def __post_init__(self) -> None:
        _require_text(self.file_id, "file_id")


@dataclass(frozen=True, slots=True)
class FileDiagnostic:
    file_id: str
    message: str
    code: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.file_id, "file_id")
        _require_text(self.message, "message")
        if self.code is not None:
            _require_text(self.code, "code")


@dataclass(frozen=True, slots=True)
class FileCompleted:
    file_id: str

    def __post_init__(self) -> None:
        _require_text(self.file_id, "file_id")


@dataclass(frozen=True, slots=True)
class FileFailed:
    file_id: str
    message: str

    def __post_init__(self) -> None:
        _require_text(self.file_id, "file_id")
        _require_text(self.message, "message")


TemplateRenderEvent: TypeAlias = (
    FileStarted | FileChunk | FileDiagnostic | FileCompleted | FileFailed
)
