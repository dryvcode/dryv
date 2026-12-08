import pytest

from dryv.engine.modules.generation.action_expansion import ActionExpansionError, expand_argv


def test_grouped_argv_expands_zipped() -> None:
    assert expand_argv(["(pnpm|bun|yarn)", "add"]) == (
        ("pnpm", "add"),
        ("bun", "add"),
        ("yarn", "add"),
    )


def test_multiple_groups_are_zipped_not_cartesian() -> None:
    assert expand_argv(["(a|b)", "(x|y)", "shared"]) == (
        ("a", "x", "shared"),
        ("b", "y", "shared"),
    )


def test_group_arity_must_match() -> None:
    with pytest.raises(ActionExpansionError):
        expand_argv(["(a|b)", "(x|y|z)"])


def test_literal_parentheses_and_pipes_are_unchanged() -> None:
    assert expand_argv(["https://example.test/a|b"]) == (("https://example.test/a|b",),)
