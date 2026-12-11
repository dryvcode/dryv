from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import TypeVar, cast

from pydantic import ValidationError

from dryv.engine.contracts.generation import DryvExample
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.work_counters import DOCUMENT_PARSE, DOCUMENT_PAYLOAD_REUSE, IR_VALIDATE, count

from .errors import DocumentValidationError, InvalidDocumentError, UnsupportedDocumentError
from .parsing import infer_format, parse_text, read_text
from .types import DocumentFamily, DocumentFormat, LoadedDocument

_IR_VERSION = "dryv.ir/v1alpha1"
_PACK_VERSION = "dryv.pack/v1alpha1"
_EXAMPLE_VERSION = "dryv.example/v1alpha1"
_USAGE_VERSION = "dryv/v1alpha1"

ContractT = TypeVar("ContractT", DryvIR, DryvPack, DryvExample, DryvUsage)


def _family_from_version(version: str) -> DocumentFamily:
    if version.startswith("dryv.ir/"):
        return DocumentFamily.IR
    if version.startswith("dryv.pack/"):
        return DocumentFamily.PACK
    if version.startswith("dryv.example/"):
        return DocumentFamily.EXAMPLE
    if version == _USAGE_VERSION:
        return DocumentFamily.USAGE
    return DocumentFamily.UNKNOWN


def _read_version(payload: object) -> str:
    if not isinstance(payload, Mapping):
        raise InvalidDocumentError("document root must be an object")

    root = cast(Mapping[object, object], payload)
    version = root.get("version")
    if not isinstance(version, str) or not version.strip():
        raise InvalidDocumentError("document root must contain a non-empty string 'version'")
    return version


def _validate_contract(
    contract_type: type[ContractT],
    version: str,
    payload: object,
) -> ContractT:
    try:
        return contract_type.model_validate(payload)
    except ValidationError as exc:
        raise DocumentValidationError(version, exc) from exc


def parse(payload: object) -> LoadedDocument:
    """Validate already-decoded boundary data and return a typed Dryv document."""

    version = _read_version(payload)
    family = _family_from_version(version)

    if family is DocumentFamily.IR:
        if version != _IR_VERSION:
            raise UnsupportedDocumentError(version, family, contract_available=True)
        count(IR_VALIDATE)
        return _validate_contract(DryvIR, version, payload)

    if family is DocumentFamily.PACK:
        if version != _PACK_VERSION:
            raise UnsupportedDocumentError(version, family, contract_available=True)
        return _validate_contract(DryvPack, version, payload)

    if family is DocumentFamily.EXAMPLE:
        if version != _EXAMPLE_VERSION:
            raise UnsupportedDocumentError(version, family, contract_available=True)
        return _validate_contract(DryvExample, version, payload)

    if family is DocumentFamily.USAGE:
        if version != _USAGE_VERSION:
            raise UnsupportedDocumentError(version, family, contract_available=True)
        return _validate_contract(DryvUsage, version, payload)

    raise UnsupportedDocumentError(version, family, contract_available=False)


# A request loads the same large document (the Runtime IR) several times: validation, planning, the trace and
# context projection each read it from the workspace. Parsing YAML is about nine tenths of the cost, so the
# decoded payload of the last large documents is kept as JSON text and decoded again for each caller. Each
# caller gets fresh dicts and lists (nothing shared, so nothing can be edited in place by another), and only
# payloads that survive a JSON round trip unchanged are kept. Keyed by the text object, which the workspace
# keeps alive for the whole request.
_PAYLOAD_CACHE_MIN_CHARS = 64 * 1024
_PAYLOAD_CACHE_ENTRIES = 4
_payload_cache: list[tuple[str, DocumentFormat, str]] = []
# Validation and planning run in worker threads, so the list is guarded.
_payload_lock = threading.Lock()


def _is_json_plain(value: object) -> bool:
    if isinstance(value, dict):
        return all(isinstance(key, str) and _is_json_plain(item) for key, item in value.items())
    if isinstance(value, list):
        return all(_is_json_plain(item) for item in value)
    return value is None or type(value) in (str, int, float, bool)


def _cached_payload(content: str, format: DocumentFormat) -> object:
    if len(content) < _PAYLOAD_CACHE_MIN_CHARS:
        count(DOCUMENT_PARSE)
        return parse_text(content, format)
    with _payload_lock:
        entries = list(_payload_cache)
    for text, cached_format, encoded in entries:
        if text is content and cached_format is format:
            count(DOCUMENT_PAYLOAD_REUSE)
            return json.loads(encoded)
    count(DOCUMENT_PARSE)
    payload = parse_text(content, format)
    if _is_json_plain(payload):
        encoded = json.dumps(payload)
        with _payload_lock:
            _payload_cache.append((content, format, encoded))
            del _payload_cache[:-_PAYLOAD_CACHE_ENTRIES]
    return payload


# One request asks for the same Runtime IR several times (validation, planning, the trace, context projection,
# action resolution), and validating a large IR into models costs about 0.1 s each time. The models are frozen
# and nothing the Engine does edits them, so the typed IR of the last few documents is shared: the same text
# object (the workspace keeps it alive for the whole request) gives the same `DryvIR`, which also lets the
# caches keyed by IR identity (selection indexes, storage snapshots) hit across those callers.
_IR_CACHE_ENTRIES = 4
_ir_cache: list[tuple[str, DocumentFormat, DryvIR]] = []
_ir_lock = threading.Lock()


def _cached_ir(content: str, format: DocumentFormat) -> LoadedDocument | None:
    with _ir_lock:
        entries = list(_ir_cache)
    for text, cached_format, ir in entries:
        if text is content and cached_format is format:
            return ir
    return None


def loads(content: str, *, format: DocumentFormat) -> LoadedDocument:
    """Parse serialized text and return its typed Dryv document.

    A Runtime IR is shared between calls that pass the same text object; every other document is built anew.
    """

    cached = _cached_ir(content, format)
    if cached is not None:
        return cached
    document = parse(_cached_payload(content, format))
    if isinstance(document, DryvIR) and len(content) >= _PAYLOAD_CACHE_MIN_CHARS:
        with _ir_lock:
            _ir_cache.append((content, format, document))
            del _ir_cache[:-_IR_CACHE_ENTRIES]
    return document


def load(path: str | Path) -> LoadedDocument:
    """Load one YAML, JSON, or JSONL Dryv document from a filesystem path."""

    document_path = Path(path)
    format = infer_format(document_path)
    return loads(read_text(document_path), format=format)
