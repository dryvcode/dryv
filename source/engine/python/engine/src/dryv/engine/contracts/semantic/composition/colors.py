"""Parse any CSS colour (hex, rgb, hsl, hwb, lab, lch, oklab, oklch, color(), named) into sRGB.

Themes keep the author's own notation for CSS targets, while targets that only know sRGB (Flutter, Android, native)
use the normalised `#RRGGBB` or `#RRGGBBAA` produced here. Wide-gamut values are clipped to sRGB.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

NAMED: dict[str, str] = {
    "transparent": "#00000000",
    "black": "#000000",
    "white": "#ffffff",
    "red": "#ff0000",
    "green": "#008000",
    "blue": "#0000ff",
    "yellow": "#ffff00",
    "orange": "#ffa500",
    "purple": "#800080",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#c0c0c0",
    "maroon": "#800000",
    "olive": "#808000",
    "lime": "#00ff00",
    "aqua": "#00ffff",
    "cyan": "#00ffff",
    "teal": "#008080",
    "navy": "#000080",
    "fuchsia": "#ff00ff",
    "magenta": "#ff00ff",
    "pink": "#ffc0cb",
    "brown": "#a52a2a",
    "gold": "#ffd700",
    "indigo": "#4b0082",
    "violet": "#ee82ee",
    "coral": "#ff7f50",
    "crimson": "#dc143c",
    "khaki": "#f0e68c",
    "ivory": "#fffff0",
    "beige": "#f5f5dc",
    "tan": "#d2b48c",
    "salmon": "#fa8072",
    "turquoise": "#40e0d0",
    "plum": "#dda0dd",
}


@dataclass(frozen=True)
class Rgba:
    r: int
    g: int
    b: int
    a: float

    def argb(self) -> str:
        return f"0x{round(self.a * 255):02X}{self.r:02X}{self.g:02X}{self.b:02X}"

    def hex(self) -> str:
        base = f"#{self.r:02X}{self.g:02X}{self.b:02X}"
        return base if self.a >= 1 else f"{base}{round(self.a * 255):02X}"


_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?"
_FUNC = re.compile(r"^(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(\s*(.*?)\s*\)$", re.I | re.S)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _encode(linear: float) -> float:
    linear = _clamp(linear)
    return 12.92 * linear if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055


def _from_linear(r: float, g: float, b: float, alpha: float) -> Rgba:
    return Rgba(
        round(_encode(r) * 255), round(_encode(g) * 255), round(_encode(b) * 255), _clamp(alpha)
    )


def _oklab(lightness: float, a: float, b: float, alpha: float) -> Rgba:
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return _from_linear(
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
        alpha,
    )


def _xyz_d50(x: float, y: float, z: float, alpha: float) -> Rgba:
    x, y, z = (
        0.9555766 * x - 0.0230393 * y + 0.0631636 * z,
        -0.0282895 * x + 1.0099416 * y + 0.0210077 * z,
        0.0122982 * x - 0.0204830 * y + 1.3299098 * z,
    )  # D50 to D65
    return _from_linear(
        3.2404542 * x - 1.5371385 * y - 0.4985314 * z,
        -0.9692660 * x + 1.8760108 * y + 0.0415560 * z,
        0.0556434 * x - 0.2040259 * y + 1.0572252 * z,
        alpha,
    )


def _lab(lightness: float, a: float, b: float, alpha: float) -> Rgba:
    fy = (lightness + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200

    def inverse(t: float) -> float:
        return t**3 if t**3 > 216 / 24389 else (116 * t - 16) / (24389 / 27)

    x = inverse(fx) * 0.3457 / 0.3585
    y = lightness / (24389 / 27) if lightness <= 8 else fy**3
    z = inverse(fz) * (1 - 0.3457 - 0.3585) / 0.3585
    return _xyz_d50(x, y, z, alpha)


def _hsl(h: float, s: float, lightness: float, alpha: float) -> Rgba:
    h = (h % 360) / 360

    def channel(offset: float) -> float:
        k = (offset + h * 12) % 12
        return lightness - s * min(lightness, 1 - lightness) * max(-1, min(k - 3, 9 - k, 1))

    return Rgba(
        round(_clamp(channel(0)) * 255),
        round(_clamp(channel(8)) * 255),
        round(_clamp(channel(4)) * 255),
        _clamp(alpha),
    )


def _split(body: str, legacy: bool = True) -> tuple[list[str], float]:
    alpha = 1.0
    if "/" in body:
        body, _, tail = body.partition("/")
        alpha = _alpha(tail.strip())
    parts = [p for p in re.split(r"[\s,]+", body.strip()) if p]
    if legacy and len(parts) == 4 and "/" not in body:  # legacy rgba(r, g, b, a)
        alpha = _alpha(parts.pop())
    return parts, alpha


def _alpha(text: str) -> float:
    return _clamp(float(text[:-1]) / 100 if text.endswith("%") else float(text))


def _number(text: str, percent_scale: float = 1.0) -> float:
    if text.lower() == "none":
        return 0.0
    return (
        float(text[:-1]) / 100 * percent_scale
        if text.endswith("%")
        else float(re.sub(r"(deg|grad|rad|turn)$", "", text))
    )


def _angle(text: str) -> float:
    lowered = text.lower()
    if lowered.endswith("turn"):
        return float(lowered[:-4]) * 360
    if lowered.endswith("grad"):
        return float(lowered[:-4]) * 0.9
    if lowered.endswith("rad"):
        return math.degrees(float(lowered[:-3]))
    return _number(lowered)


def parse_css_color(text: str) -> Rgba | None:
    value = text.strip().lower()
    if value in NAMED:
        value = NAMED[value]
    if value.startswith("#"):
        digits = value[1:]
        if not re.fullmatch(r"[0-9a-f]+", digits) or len(digits) not in (3, 4, 6, 8):
            return None
        if len(digits) in (3, 4):
            digits = "".join(c * 2 for c in digits)
        alpha = int(digits[6:8], 16) / 255 if len(digits) == 8 else 1.0
        return Rgba(int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16), alpha)
    match = _FUNC.match(value)
    if match is None:
        return None
    name, body = match.group(1).lower(), match.group(2)
    try:
        parts, alpha = _split(body, name != "color")
        if name.startswith("rgb") and len(parts) == 3:
            r, g, b = (_number(p, 255) for p in parts)
            return Rgba(
                round(_clamp(r, 0, 255)), round(_clamp(g, 0, 255)), round(_clamp(b, 0, 255)), alpha
            )
        if name.startswith("hsl") and len(parts) == 3:
            return _hsl(
                _angle(parts[0]), _clamp(_number(parts[1])), _clamp(_number(parts[2])), alpha
            )
        if name == "hwb" and len(parts) == 3:
            w, bl = _clamp(_number(parts[1])), _clamp(_number(parts[2]))
            if w + bl >= 1:
                gray = round(w / (w + bl) * 255)
                return Rgba(gray, gray, gray, alpha)
            base = _hsl(_angle(parts[0]), 1.0, 0.5, alpha)
            scale = 1 - w - bl
            return Rgba(
                round((base.r / 255 * scale + w) * 255),
                round((base.g / 255 * scale + w) * 255),
                round((base.b / 255 * scale + w) * 255),
                alpha,
            )
        if name in ("lab", "lch") and len(parts) == 3:
            lightness = _number(parts[0], 100)
            if name == "lab":
                return _lab(lightness, _number(parts[1], 125), _number(parts[2], 125), alpha)
            c, h = _number(parts[1], 150), math.radians(_angle(parts[2]))
            return _lab(lightness, c * math.cos(h), c * math.sin(h), alpha)
        if name in ("oklab", "oklch") and len(parts) == 3:
            lightness = _number(parts[0])
            if name == "oklab":
                return _oklab(lightness, _number(parts[1], 0.4), _number(parts[2], 0.4), alpha)
            c, h = _number(parts[1], 0.4), math.radians(_angle(parts[2]))
            return _oklab(lightness, c * math.cos(h), c * math.sin(h), alpha)
        if name == "color" and len(parts) == 4 and parts[0] in ("srgb", "display-p3"):
            r, g, b = (_clamp(_number(p)) for p in parts[1:])
            if parts[0] == "display-p3":
                lin = [
                    c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)
                ]
                r, g, b = (
                    1.2249401 * lin[0] - 0.2249404 * lin[1],
                    -0.0420569 * lin[0] + 1.0420571 * lin[1],
                    -0.0196376 * lin[0] - 0.0786361 * lin[1] + 1.0982735 * lin[2],
                )
                return _from_linear(r, g, b, alpha)
            return Rgba(round(r * 255), round(g * 255), round(b * 255), alpha)
    except (ValueError, ZeroDivisionError):
        return None
    return None


def normalise(text: str) -> str:
    """The `#RRGGBB[AA]` form of a colour, or raise ValueError naming the accepted notations."""
    parsed = parse_css_color(text)
    if parsed is None:
        raise ValueError(
            f"{text!r} is not a colour; use hex, rgb(), hsl(), hwb(), lab(), lch(), oklab(), oklch(), color(srgb|display-p3) or a name"
        )
    return parsed.hex()


def to_argb(text: str) -> str:
    """The `0xAARRGGBB` form of a colour (Dart, Android), or raise ValueError."""
    parsed = parse_css_color(text)
    if parsed is None:
        normalise(text)  # raises with the accepted notations
        raise ValueError(text)
    return parsed.argb()
