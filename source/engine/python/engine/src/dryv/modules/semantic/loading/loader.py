from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TypeVar, cast

from pydantic import ValidationError

from dryv.contracts.generation import DryvExample
from dryv.contracts.generation.packs import DryvPack
from dryv.contracts.generation.usage import DryvUsage
from dryv.contracts.semantic import DryvIR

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


def loads(content: str, *, format: DocumentFormat) -> LoadedDocument:
    """Parse serialized text and return its typed Dryv document."""

    return parse(parse_text(content, format))


def load(path: str | Path) -> LoadedDocument:
    """Load one YAML, JSON, or JSONL Dryv document from a filesystem path."""

    document_path = Path(path)
    format = infer_format(document_path)
    return loads(read_text(document_path), format=format)
