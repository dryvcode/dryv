from __future__ import annotations

from dryv.engine.contracts.generation.context import NameContext, SemanticLinkContext


def _name(value: str = "User") -> NameContext:
    return NameContext(
        raw=value,
        local=value,
        qualified=value,
        camel="user",
        pascal="User",
        snake="user",
        kebab="user",
        constant="USER",
        title="User",
    )


def test_name_context_has_exact_finite_variants() -> None:
    assert tuple(NameContext.model_fields) == (
        "raw",
        "local",
        "qualified",
        "camel",
        "pascal",
        "snake",
        "kebab",
        "constant",
        "title",
    )


def test_semantic_identity_is_opaque_and_distinct_from_name() -> None:
    link = SemanticLinkContext(
        id="semantic:opaque:42",
        subject="schema",
        name=_name("User"),
    )

    assert link.id == "semantic:opaque:42"
    assert link.id != link.name.raw
    assert tuple(SemanticLinkContext.model_fields) == ("id", "subject", "name")
