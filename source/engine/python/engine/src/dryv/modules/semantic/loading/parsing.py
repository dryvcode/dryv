from __future__ import annotations

import json
from pathlib import Path

import yaml

from .errors import DocumentParseError, DocumentReadError, UnsupportedDocumentFormatError
from .types import DocumentFormat

_YAML_TIMESTAMP_TAG = "tag:yaml.org,2002:timestamp"


# libyaml's C parser when available; resolution and construction stay the safe Python ones.
_SafeLoaderBase: type[yaml.SafeLoader] = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class _DryvSafeLoader(_SafeLoaderBase):  # type: ignore[valid-type,misc]
    """Safe YAML loader that keeps timestamp-looking values as strings."""


_DryvSafeLoader.yaml_implicit_resolvers = {
    key: [resolver for resolver in resolvers if resolver[0] != _YAML_TIMESTAMP_TAG]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}

_JSONL_REGISTRIES: dict[str, str] = {
    "group": "groups",
    "schema": "schemas",
    "query": "queries",
    "expression": "expressions",
    "policy": "policies",
    "failure": "failures",
    "event": "events",
    "operation": "operations",
    "view": "views",
    "workflow": "workflows",
    "surface": "surfaces",
    "theme": "themes",
    "feature": "features",
    "application": "applications",
    "store": "stores",
}

_JSONL_PROPERTY_REGISTRIES: dict[str, str] = {
    "property-primitive": "primitives",
    "property-enum": "enums",
    "property-composite": "composites",
    "property-literal": "literals",
    "property-union": "unions",
    "property-record": "records",
    "property-tuple": "tuples",
    "property-generic": "generics",
    "property-temporal": "temporal",
}


def infer_format(path: Path) -> DocumentFormat:
    suffix = path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        return DocumentFormat.YAML
    if suffix == ".json":
        return DocumentFormat.JSON
    if suffix == ".jsonl":
        return DocumentFormat.JSONL
    raise UnsupportedDocumentFormatError(path)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DocumentReadError(path, str(exc)) from exc


def _parse_jsonl_record(line: str, line_number: int) -> dict[str, object]:
    try:
        value = json.loads(line)
    except json.JSONDecodeError as exc:
        raise DocumentParseError(DocumentFormat.JSONL, f"line {line_number}: {exc}") from exc
    if not isinstance(value, dict):
        raise DocumentParseError(
            DocumentFormat.JSONL, f"line {line_number}: record must be a JSON object"
        )
    return value


def _parse_ir_jsonl(content: str) -> object:
    lines = [(number, line) for number, line in enumerate(content.splitlines(), 1) if line.strip()]
    if not lines:
        raise DocumentParseError(DocumentFormat.JSONL, "document is empty")

    first_number, first_line = lines[0]
    header = _parse_jsonl_record(first_line, first_number)
    if header.get("kind") != "document":
        raise DocumentParseError(
            DocumentFormat.JSONL, "first record must be the Runtime IR document header"
        )
    version = header.get("version")
    key = header.get("key")
    if not isinstance(version, str) or not version.strip():
        raise DocumentParseError(DocumentFormat.JSONL, "document header requires version")
    if not isinstance(key, str) or not key.strip():
        raise DocumentParseError(DocumentFormat.JSONL, "document header requires key")

    payload: dict[str, object] = {"version": version, "key": key, "properties": {}}
    properties: dict[str, object] = {}
    payload["properties"] = properties
    seen_info = False

    for line_number, line in lines[1:]:
        record = _parse_jsonl_record(line, line_number)
        kind = record.get("kind")
        if not isinstance(kind, str) or not kind:
            raise DocumentParseError(
                DocumentFormat.JSONL,
                f"line {line_number}: record kind must be a non-empty string",
            )
        if kind == "document":
            raise DocumentParseError(
                DocumentFormat.JSONL, f"line {line_number}: duplicate document header"
            )
        if kind == "info":
            if seen_info:
                raise DocumentParseError(
                    DocumentFormat.JSONL, f"line {line_number}: duplicate info record"
                )
            payload["info"] = record.get("value")
            seen_info = True
            continue

        name = record.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DocumentParseError(
                DocumentFormat.JSONL,
                f"line {line_number}: {kind} record requires a non-empty name",
            )

        property_field = _JSONL_PROPERTY_REGISTRIES.get(kind)
        if property_field is not None:
            registry = properties.setdefault(property_field, {})
        else:
            document_field = _JSONL_REGISTRIES.get(kind)
            if document_field is None:
                raise DocumentParseError(
                    DocumentFormat.JSONL,
                    f"line {line_number}: unsupported Runtime IR record kind {kind!r}",
                )
            registry = payload.setdefault(document_field, {})

        if not isinstance(registry, dict):
            raise DocumentParseError(
                DocumentFormat.JSONL, f"line {line_number}: invalid registry state for {kind}"
            )
        if name in registry:
            raise DocumentParseError(
                DocumentFormat.JSONL, f"line {line_number}: duplicate {kind} record {name!r}"
            )
        registry[name] = record.get("value")

    if not seen_info:
        raise DocumentParseError(DocumentFormat.JSONL, "Runtime IR JSONL requires an info record")
    return payload


def parse_text(content: str, format: DocumentFormat) -> object:
    if not content.strip():
        raise DocumentParseError(format, "document is empty")
    if format is DocumentFormat.JSONL:
        return _parse_ir_jsonl(content)
    try:
        if format is DocumentFormat.JSON:
            return json.loads(content)
        return yaml.load(content, Loader=_DryvSafeLoader)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise DocumentParseError(format, str(exc)) from exc
