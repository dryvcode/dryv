from __future__ import annotations

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.interaction.theme import theme as native_theme
from dryv.author.modules.interaction.theme import theme_mode as native_theme_mode
from dryv.author.modules.interaction.theme import token as native_token
from dryv.author.theme import Color, Mode, Theme, Token, Tokens
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_theme_tokens_aliases_and_modes_match_official(tmp_path: Path) -> None:
    class Brand(Tokens):
        white = Token.color("#ffffff")
        black = Token.color("#000000")
        background = Token.alias(white)
        spacing = Token.dimension(8)

    group = dryv.Group("theme")
    group.theme(
        "Brand",
        Theme(
            Brand,
            roles={"surface.background": Brand.background},
            modes={"dark": Mode({"surface.background": Brand.black}, scheme="dark")},
        ),
    )
    actual = compile_ir(dryv.App("theme").groups(group).snapshot())
    official = native_dryv.group("theme")
    official.themes(
        {
            "Brand": native_theme(
                {
                    "white": native_token.color("#ffffff"),
                    "black": native_token.color("#000000"),
                    "background": native_token.alias("color", "white"),
                    "spacing": native_token.dimension(8),
                },
                {"surface.background": "background"},
                {"dark": native_theme_mode({"surface.background": "black"}, color_scheme="dark")},
            )
        }
    )
    expected = compile_ir(native_dryv.app("theme").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "theme"))


def test_theme_rejects_alias_cycles_and_foreign_collections() -> None:
    class Cycle(Tokens):
        first: Token[Color] = Token.alias(lambda: Cycle.second)
        second: Token[Color] = Token.alias(lambda: Cycle.first)

    group = dryv.Group("cycle")
    group.theme("Cycle", Theme(Cycle, roles={}))
    with pytest.raises(native_AuthoringError, match="alias cycle"):
        dryv.App("cycle").groups(group).snapshot()

    class Other(Tokens):
        black = Token.color("black")

    class Local(Tokens):
        black = Token.alias(Other.black)

    local = dryv.Group("foreign_tokens")
    local.theme("Local", Theme(Local, roles={}))
    with pytest.raises(native_AuthoringError, match="not in this collection"):
        dryv.App("foreign_tokens").groups(local).snapshot()


def test_long_theme_alias_chains_do_not_recurse_in_author_lowering() -> None:
    tokens: dict[str, Token[Color]] = {"base": Token.color("#ffffff")}
    previous = tokens["base"]
    for index in range(1100):
        previous = Token.alias(previous)
        tokens[f"alias{index}"] = previous
    collection: type[Tokens] = type("LongChain", (Tokens,), tokens)
    group = dryv.Group("longtheme")
    group.theme("LongChain", Theme(collection, roles={}))
    state = dryv.App("longtheme").groups(group).snapshot()
    assert len(state.declarations) == 1
