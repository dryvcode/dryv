import pytest

from dryv.engine.contracts.semantic.composition.colors import normalise, parse_css_color
from dryv.engine.contracts.semantic.composition.theme import ColorThemeToken, ThemeShadowValue

CASES = {
    "#F2ECE0": "#F2ECE0",
    "#abc": "#AABBCC",
    "rgb(180 84 47 / 50%)": "#B4542F80",
    "rgba(0,0,0,.25)": "#00000040",
    "hsl(24 60% 46%)": "#BC672F",
    "teal": "#008080",
    "color(srgb 1 0 0 / .5)": "#FF000080",
}


@pytest.mark.parametrize(("text", "expected"), CASES.items())
def test_notations_normalise_to_srgb_hex(text: str, expected: str) -> None:
    assert normalise(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "oklch(0.62 0.14 40)",
        "oklab(0.6 0.1 0.05)",
        "lab(55 40 45)",
        "lch(55 60 40)",
        "hwb(30 10% 20%)",
        "color(display-p3 0.9 0.4 0.2)",
    ],
)
def test_perceptual_and_wide_gamut_notations_resolve(text: str) -> None:
    assert parse_css_color(text) is not None


def test_a_token_accepts_any_notation_and_rejects_nonsense() -> None:
    assert ColorThemeToken(value="oklch(0.62 0.14 40)").value == "oklch(0.62 0.14 40)"
    with pytest.raises(ValueError, match="not a colour"):
        ColorThemeToken(value="nope(1)")
    with pytest.raises(ValueError):
        ThemeShadowValue.model_validate(
            {
                "color": "x",
                "offset_x": {"value": 0, "unit": "px"},
                "offset_y": {"value": 0, "unit": "px"},
                "blur": {"value": 0, "unit": "px"},
                "spread": {"value": 0, "unit": "px"},
            }
        )
