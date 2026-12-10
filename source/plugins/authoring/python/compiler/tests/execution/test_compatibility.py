from __future__ import annotations

import pytest

import dryv.compiler.compatibility as compatibility_module
from dryv.compiler.compatibility import AuthorCompatibilityError, validate_author_compatibility


def test_accepts_matching_author_sdk() -> None:
    result = validate_author_compatibility()
    assert result.author_version
    assert result.representation == "dryv.author.python/v1alpha5"


def test_rejects_unsupported_author_sdk_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compatibility_module, "author_version", "9.0.0")

    with pytest.raises(AuthorCompatibilityError, match="incompatible"):
        validate_author_compatibility()


def test_protocol_version_matches_the_engine() -> None:
    from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION as ENGINE_PROTOCOL

    from dryv.compiler.version import AUTHORING_PROTOCOL_VERSION

    assert AUTHORING_PROTOCOL_VERSION == ENGINE_PROTOCOL
