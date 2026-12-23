"""Exact, reviewed string constraints and their PostgreSQL CHECK expressions."""

from __future__ import annotations

import re


def _address_pattern() -> str:
    """IPv4 or IPv6, including a compressed run and a two-word IPv4 suffix."""
    octet = r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"
    ipv4 = rf"(?:{octet}\.){{3}}{octet}"
    word = r"[0-9a-fA-F]{1,4}"
    tail = rf"(?:{word}:{word}|{ipv4})"
    forms = [ipv4, rf"(?:{word}:){{6}}{tail}"]
    for right in range(8):
        # The double colon stands for at least one of the eight words.
        before = rf"(?:{word}(?::{word}){{0,{6 - right}}})?" if right < 7 else ""
        if right == 0:
            after = ""
        elif right == 1:
            after = word
        else:
            after = rf"(?:{word}:){{{right - 2}}}{tail}"
        forms.append(f"{before}::{after}")
    return "^(?:" + "|".join(forms) + ")$"


# C collation has ASCII character classes. Spell out the Engine's Unicode whitespace
# set. PostgreSQL text cannot contain NUL, so the control range begins at U+0001.
_SPACE = (
    r"\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a"
    r"\u2028\u2029\u202f\u205f\u3000"
)
_CONTROL = r"\u0001-\u001f\u007f"
_PART = r"[a-z0-9]+(?:[._-][a-z0-9]+)*"
_SCOPE = rf"^{_PART}(?::{_PART})*$"
IP_ADDRESS_PATTERN = _address_pattern()

# Keys are the full, sorted IR match lists. These rules also require the two
# line-break exclusions. PostgreSQL's end anchor is strict even on a final LF.
_GIT_OBJECT_ID = r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$"
_LINE_RULES = {
    (_GIT_OBJECT_ID,): (_GIT_OBJECT_ID,),
    (r"\S", r"^[^\x00-\x1f\x7f]+$"): (rf"[^{_SPACE}]", rf"^[^{_CONTROL}]+$"),
    (r"^[^\s\x00-\x1f\x7f]+$",): (rf"^[^{_CONTROL}{_SPACE}]+$",),
    (_SCOPE,): (_SCOPE,),
    (IP_ADDRESS_PATTERN,): (IP_ADDRESS_PATTERN,),
}
_CHECK_PATTERNS = frozenset(item for checks in _LINE_RULES.values() for item in checks)


def _ascii_pattern(pattern: str) -> bool:
    if pattern == "^[a-z0-9]+([.-][a-z0-9]+)*$":
        return True
    matched = re.fullmatch(r"\^\[(?:0-9|0-9a-f|0-9A-F)\]\{([1-9][0-9]{0,2})\}\$", pattern)
    return matched is not None and int(matched[1]) <= 255


def reviewed_matches(match: list[str] | None, deny: list[str] | None) -> tuple[str, ...] | None:
    """Lower all conditions together. An unrecognised combination cannot be weakened."""
    # PostgreSQL text already excludes NUL. No additional regex is necessary.
    if match == [r"^[^\x00]*$"] and deny is None:
        return ()
    # ASCII allowlists exclude both line breaks, including a trailing newline in PostgreSQL.
    if match and len(match) == 1 and deny in (None, ["\n", "\r"]) and _ascii_pattern(match[0]):
        return (match[0],)
    if match and deny == ["\n", "\r"]:
        return _LINE_RULES.get(tuple(match))
    return None


def supported_check_pattern(pattern: str) -> bool:
    """Snapshot input must be a reviewed PostgreSQL expression, never arbitrary regex."""
    return pattern in _CHECK_PATTERNS or _ascii_pattern(pattern)
