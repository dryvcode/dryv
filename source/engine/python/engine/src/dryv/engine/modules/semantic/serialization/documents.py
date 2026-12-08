from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from typing import Any, Literal, TypeAlias

import yaml

from dryv.engine.contracts.semantic import DryvIR

RuntimeIRFormat: TypeAlias = Literal["json", "yaml", "jsonl"]

_PROPERTY_REGISTRIES: tuple[tuple[str, str], ...] = (
    ("property-primitive", "primitives"),
    ("property-enum", "enums"),
    ("property-composite", "composites"),
    ("property-literal", "literals"),
    ("property-union", "unions"),
    ("property-record", "records"),
    ("property-tuple", "tuples"),
    ("property-generic", "generics"),
    ("property-temporal", "temporal"),
)

_REGISTRIES: tuple[tuple[str, str], ...] = (
    ("group", "groups"),
    ("schema", "schemas"),
    ("query", "queries"),
    ("expression", "expressions"),
    ("policy", "policies"),
    ("failure", "failures"),
    ("event", "events"),
    ("operation", "operations"),
    ("view", "views"),
    ("workflow", "workflows"),
    ("surface", "surfaces"),
    ("theme", "themes"),
    ("feature", "features"),
    ("application", "applications"),
    ("store", "stores"),
)


def _boundary_value(ir: DryvIR) -> dict[str, Any]:
    value = ir.model_dump(mode="json", by_alias=True, exclude_none=True)
    if not ir.queries:
        value.pop("queries", None)
    return value


def serialize_ir_json(ir: DryvIR) -> str:
    return json.dumps(_boundary_value(ir), sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def serialize_ir_yaml(ir: DryvIR) -> str:
    return yaml.safe_dump(
        _boundary_value(ir),
        sort_keys=True,
        allow_unicode=True,
        default_flow_style=False,
    )


def _named_records(kind: str, registry: object) -> Iterator[dict[str, object]]:
    if not isinstance(registry, Mapping):
        raise TypeError(f"canonical {kind} registry must be a mapping")
    entries: list[tuple[str, object]] = []
    for raw_name, value in registry.items():
        if not isinstance(raw_name, str):
            raise TypeError(f"canonical {kind} registry keys must be strings")
        entries.append((raw_name, value))
    for name, value in sorted(entries, key=lambda item: item[0]):
        yield {"kind": kind, "name": name, "value": value}


def iter_ir_jsonl_records(ir: DryvIR) -> Iterator[dict[str, object]]:
    value = _boundary_value(ir)
    yield {"kind": "document", "version": value["version"], "key": value["key"]}
    yield {"kind": "info", "value": value["info"]}

    for kind, field in _REGISTRIES[:1]:
        yield from _named_records(kind, value.get(field, {}))

    properties = value.get("properties", {})
    if not isinstance(properties, Mapping):
        raise TypeError("canonical properties registry must be a mapping")
    for kind, field in _PROPERTY_REGISTRIES:
        yield from _named_records(kind, properties.get(field, {}))

    for kind, field in _REGISTRIES[1:]:
        yield from _named_records(kind, value.get(field, {}))


def serialize_ir_jsonl(ir: DryvIR) -> str:
    return "".join(
        f"{json.dumps(record, sort_keys=True, separators=(',', ':'), ensure_ascii=False)}\n"
        for record in iter_ir_jsonl_records(ir)
    )


def serialize_ir(ir: DryvIR, format: RuntimeIRFormat) -> str:
    if format == "json":
        return serialize_ir_json(ir)
    if format == "yaml":
        return serialize_ir_yaml(ir)
    if format == "jsonl":
        return serialize_ir_jsonl(ir)
    raise ValueError(f"unsupported Runtime IR format {format!r}")
