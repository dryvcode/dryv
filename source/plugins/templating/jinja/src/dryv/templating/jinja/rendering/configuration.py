"""Explicit Jinja rendering configuration derived from typed Dryv JSON."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.api.contracts.json import JsonObject, JsonValue


@dataclass(frozen=True, slots=True)
class JinjaRenderConfiguration:
    undefined: str = "strict"
    autoescape: bool = False
    trim_blocks: bool = False
    lstrip_blocks: bool = False
    keep_trailing_newline: bool = False

    @classmethod
    def from_contract(cls, configuration: JsonObject) -> JinjaRenderConfiguration:
        undefined = "strict"
        autoescape = False
        trim_blocks = False
        lstrip_blocks = False
        keep_trailing_newline = False

        for field in configuration.fields:
            if field.name == "undefined":
                undefined = _enum(field.value, field.name, {"strict"})
            elif field.name == "autoescape":
                autoescape = _boolean(field.value, field.name)
            elif field.name == "trimBlocks":
                trim_blocks = _boolean(field.value, field.name)
            elif field.name == "lstripBlocks":
                lstrip_blocks = _boolean(field.value, field.name)
            elif field.name == "keepTrailingNewline":
                keep_trailing_newline = _boolean(field.value, field.name)
            else:
                raise ValueError(f"unsupported Jinja configuration field: {field.name!r}")

        return cls(
            undefined=undefined,
            autoescape=autoescape,
            trim_blocks=trim_blocks,
            lstrip_blocks=lstrip_blocks,
            keep_trailing_newline=keep_trailing_newline,
        )


def _boolean(value: JsonValue, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"Jinja configuration {field!r} must be a boolean")
    return value


def _enum(value: JsonValue, field: str, allowed: set[str]) -> str:
    if not isinstance(value, str) or value not in allowed:
        expected = ", ".join(sorted(allowed))
        raise ValueError(f"Jinja configuration {field!r} must be one of: {expected}")
    return value
