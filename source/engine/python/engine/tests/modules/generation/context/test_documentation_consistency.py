from __future__ import annotations

from tests.support.paths import REPOSITORY_ROOT


def _read(relative: str) -> str:
    return (REPOSITORY_ROOT / relative).read_text(encoding="utf-8")


def test_event_payload_documentation_uses_semantic_value_context() -> None:
    document = _read("docs/reference/context/event.md")

    assert "event.payload" in document
    assert "SemanticValueContext\\|null" in document
    assert "SemanticLinkContext\\|null` | Property/schema payload." not in document


def test_schema_feature_documentation_is_singular() -> None:
    document = _read("docs/reference/context/schema.md")

    assert "schema.feature" in document
    assert "SemanticLinkContext\\|null" in document
    assert "schema.feature` | `SemanticLinkContext[]" not in document


def test_failure_payload_documentation_keeps_type_context_exception() -> None:
    shared = _read("docs/reference/context/shared/README.md")
    failure = _read("docs/reference/context/failure.md")

    assert "Failure payloads intentionally use `TypeContext`." in shared
    assert "failure.payload" in failure
    assert "TypeContext\\|null" in failure
