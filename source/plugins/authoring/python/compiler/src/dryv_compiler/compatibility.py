from __future__ import annotations

from dataclasses import dataclass

from dryv_author import AUTHOR_REPRESENTATION_VERSION
from dryv_author import __version__ as author_version
from packaging.specifiers import SpecifierSet
from packaging.version import InvalidVersion, Version

from .version import AUTHOR_COMPATIBILITY, AUTHOR_REPRESENTATION


class AuthorCompatibilityError(RuntimeError):
    """Raised when an author SDK cannot be consumed by this compiler."""


@dataclass(frozen=True, slots=True)
class AuthorCompatibility:
    author_version: str
    supported_versions: str
    representation: str


def current_author_compatibility() -> AuthorCompatibility:
    return AuthorCompatibility(
        author_version=author_version,
        supported_versions=AUTHOR_COMPATIBILITY,
        representation=AUTHOR_REPRESENTATION_VERSION,
    )


def validate_author_details(author_version_value: str, representation: str) -> AuthorCompatibility:
    compatibility = AuthorCompatibility(
        author_version=author_version_value,
        supported_versions=AUTHOR_COMPATIBILITY,
        representation=representation,
    )
    try:
        parsed = Version(compatibility.author_version)
    except InvalidVersion as exc:
        raise AuthorCompatibilityError(
            f"installed dryv-author version {compatibility.author_version!r} is invalid"
        ) from exc

    if parsed not in SpecifierSet(compatibility.supported_versions):
        raise AuthorCompatibilityError(
            "installed dryv-author version "
            f"{compatibility.author_version!r} is incompatible with compiler requirement "
            f"{compatibility.supported_versions!r}"
        )
    if compatibility.representation != AUTHOR_REPRESENTATION:
        raise AuthorCompatibilityError(
            "installed dryv-author compiler-facing representation "
            f"{compatibility.representation!r} is incompatible with {AUTHOR_REPRESENTATION!r}"
        )
    return compatibility


def validate_author_compatibility() -> AuthorCompatibility:
    compatibility = current_author_compatibility()
    return validate_author_details(
        compatibility.author_version,
        compatibility.representation,
    )
