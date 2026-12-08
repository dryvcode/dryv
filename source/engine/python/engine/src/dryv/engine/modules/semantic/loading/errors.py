from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from .types import DocumentFamily, DocumentFormat


class LoaderError(Exception):
    """Base error raised by the Dryv loader."""


class DocumentReadError(LoaderError):
    def __init__(self, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Unable to read Dryv document '{path}': {reason}")


class WorkspaceResourceNotFoundError(LoaderError):
    def __init__(self, path: str) -> None:
        self.path = path
        super().__init__(f"Virtual workspace does not contain resource '{path}'")


class WorkspaceResourceTypeError(LoaderError):
    def __init__(self, path: str, expected: str, actual: str) -> None:
        self.path = path
        self.expected = expected
        self.actual = actual
        super().__init__(f"Virtual workspace resource '{path}' must be {expected}, got {actual}")


class DocumentParseError(LoaderError):
    def __init__(self, format: DocumentFormat, reason: str) -> None:
        self.format = format
        self.reason = reason
        super().__init__(f"Unable to parse {format.value} Dryv document: {reason}")


class UnsupportedDocumentFormatError(LoaderError):
    def __init__(self, path: Path) -> None:
        self.path = path
        super().__init__(
            f"Unsupported Dryv document format for '{path}'. Expected .yaml, .yml, .json, or .jsonl"
        )


class UnsupportedDocumentError(LoaderError):
    def __init__(
        self,
        version: str,
        family: DocumentFamily,
        *,
        contract_available: bool,
    ) -> None:
        self.version = version
        self.family = family
        self.contract_available = contract_available

        if family is DocumentFamily.UNKNOWN:
            message = f"Unsupported Dryv document version '{version}'"
        elif contract_available:
            message = f"Unsupported {family.value} document version '{version}'"
        else:
            message = (
                f"Dryv {family.value} document '{version}' was detected, but its typed contract "
                "has not been implemented yet"
            )

        super().__init__(message)


class InvalidDocumentError(LoaderError):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Invalid Dryv document: {reason}")


_REPORTED_ISSUES = 3


class DocumentValidationError(LoaderError):
    def __init__(self, version: str, validation_error: ValidationError) -> None:
        self.version = version
        self.validation_error = validation_error
        issues = validation_error.errors()
        details = "; ".join(
            f"{'.'.join(str(part) for part in issue['loc'])}: {issue['msg']}"
            for issue in issues[:_REPORTED_ISSUES]
        )
        more = len(issues) - _REPORTED_ISSUES
        suffix = f" (+{more} more)" if more > 0 else ""
        super().__init__(
            f"Dryv document '{version}' does not match its typed contract: {details}{suffix}"
        )
