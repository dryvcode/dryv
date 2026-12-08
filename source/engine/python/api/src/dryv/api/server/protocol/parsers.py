"""Runtime parsers from untrusted client payloads into typed Dryv contracts."""

from __future__ import annotations

import base64
import binascii
import json
import math
from collections.abc import Mapping
from typing import TypeVar

from dryv.engine.contracts.engine import (
    AuthorDeveloperRequest,
    GenerateRequest,
    PackDeveloperRequest,
    PlanRequest,
    PrepareRequest,
    ValidateRequest,
)
from dryv.engine.contracts.engine.environment import EnvironmentResponse
from pydantic import ValidationError

from dryv.api.contracts import JsonArray, JsonField, JsonObject, JsonValue
from dryv.api.contracts.api import API_PROTOCOL_VERSION, GenerationStart

RequestT = TypeVar("RequestT", PrepareRequest, ValidateRequest, PlanRequest, GenerateRequest)


def _object(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise ValueError(f"{field} keys must be strings")
    return value


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _reject_unknown(value: Mapping[str, object], allowed: frozenset[str], field: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"{field} contains unsupported fields: {sorted(unknown)!r}")


def _parse_request(
    contract_type: type[RequestT],
    value: object,
    field: str,
) -> RequestT:
    try:
        return contract_type.model_validate(value)
    except ValidationError as exc:
        raise ValueError(f"invalid {field}: {exc}") from exc


def parse_prepare_request(value: object) -> PrepareRequest:
    return _parse_request(PrepareRequest, value, "prepare request")


def parse_validate_request(value: object) -> ValidateRequest:
    return _parse_request(ValidateRequest, value, "validate request")


def parse_plan_request(value: object) -> PlanRequest:
    return _parse_request(PlanRequest, value, "plan request")


def parse_generate_request(value: object) -> GenerateRequest:
    return _parse_request(GenerateRequest, value, "generate request")


def parse_pack_developer_request(value: object) -> PackDeveloperRequest:
    decoded = _decode_environment_value(value, "pack developer request")
    try:
        return PackDeveloperRequest.model_validate(decoded)
    except ValidationError as exc:
        raise ValueError(f"invalid pack developer request: {exc}") from exc


def parse_author_developer_request(value: object) -> AuthorDeveloperRequest:
    try:
        return AuthorDeveloperRequest.model_validate(value)
    except ValidationError as exc:
        raise ValueError(f"invalid author developer request: {exc}") from exc


def _decode_environment_value(value: object, field: str) -> object:
    if isinstance(value, list):
        return [
            _decode_environment_value(item, f"{field}[{index}]") for index, item in enumerate(value)
        ]
    if not isinstance(value, Mapping):
        return value

    data = _object(value, field)
    decoded: dict[str, object] = {
        key: _decode_environment_value(item, f"{field}.{key}")
        for key, item in data.items()
        if key != "encoding"
    }

    if data.get("kind") == "binary":
        encoding = data.get("encoding")
        if encoding != "base64":
            raise ValueError(f"{field}.encoding must be 'base64' for binary resources")
        content = data.get("content")
        if not isinstance(content, str):
            raise ValueError(f"{field}.content must be a base64 string")
        try:
            decoded["content"] = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"{field}.content must be valid base64") from exc
    elif "encoding" in data:
        raise ValueError(f"{field}.encoding is only valid for binary resources")

    return decoded


def parse_environment_response(value: object) -> EnvironmentResponse:
    decoded = _decode_environment_value(value, "environment response")
    try:
        return EnvironmentResponse.model_validate(decoded)
    except ValidationError as exc:
        raise ValueError(f"invalid environment response: {exc}") from exc


def parse_environment_response_text(raw: str) -> EnvironmentResponse:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("environment response must be valid JSON") from exc
    return parse_environment_response(value)


def parse_json_value(value: object, field: str = "value") -> JsonValue:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{field} must not contain NaN or Infinity")
        return value
    if isinstance(value, list):
        return JsonArray(
            tuple(parse_json_value(item, f"{field}[{index}]") for index, item in enumerate(value))
        )
    if isinstance(value, Mapping):
        fields: list[JsonField] = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{field} keys must be strings")
            fields.append(JsonField(key, parse_json_value(item, f"{field}.{key}")))
        return JsonObject(tuple(fields))
    raise ValueError(f"{field} must contain JSON-compatible values")


def parse_json_object(value: object, field: str = "value") -> JsonObject:
    parsed = parse_json_value(value, field)
    if not isinstance(parsed, JsonObject):
        raise ValueError(f"{field} must be an object")
    return parsed


def parse_generation_start_text(raw: str) -> GenerationStart:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("generation message must be valid JSON") from exc
    return parse_generation_start(value)


def parse_generation_start(value: object) -> GenerationStart:
    data = _object(value, "generation message")
    _reject_unknown(
        data,
        frozenset({"type", "api_version", "request", "options"}),
        "generation message",
    )
    if _string(data.get("type"), "type") != "generation.start":
        raise ValueError("first generation message must be generation.start")
    api_version = _string(data.get("api_version"), "api_version")
    if api_version != API_PROTOCOL_VERSION:
        raise ValueError(
            f"unsupported API protocol version {api_version!r}; expected {API_PROTOCOL_VERSION!r}"
        )
    omit_trace = True
    path_table = False
    stream_artifacts = False
    if data.get("options") is not None:
        options = _object(data.get("options"), "generation options")
        _reject_unknown(
            options,
            frozenset({"omit_completion_trace", "path_table", "stream_artifacts"}),
            "generation options",
        )
        flag = options.get("omit_completion_trace", True)
        if not isinstance(flag, bool):
            raise ValueError("generation options.omit_completion_trace must be a boolean")
        omit_trace = flag
        table_flag = options.get("path_table", False)
        if not isinstance(table_flag, bool):
            raise ValueError("generation options.path_table must be a boolean")
        path_table = table_flag
        stream_flag = options.get("stream_artifacts", False)
        if not isinstance(stream_flag, bool):
            raise ValueError("generation options.stream_artifacts must be a boolean")
        stream_artifacts = stream_flag
    return GenerationStart(
        request=parse_generate_request(data.get("request")),
        omit_completion_trace=omit_trace,
        path_table=path_table,
        stream_artifacts=stream_artifacts,
    )
