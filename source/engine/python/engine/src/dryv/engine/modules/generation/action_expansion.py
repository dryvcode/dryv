"""Pure expansion of compressed action argv declarations."""

from __future__ import annotations

import re
from collections.abc import Sequence

_GROUP = re.compile(r"^\(([^()]*)\)$")


class ActionExpansionError(ValueError):
    pass


def expand_argv(argv: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Expand zipped ``(a|b|c)`` argv tokens; all groups must have equal arity."""
    choices: list[list[str]] = []
    arity: int | None = None
    for token in argv:
        match = _GROUP.fullmatch(token)
        if match is None:
            choices.append([token])
            continue
        values = match.group(1).split("|")
        if not values or any(not value for value in values):
            raise ActionExpansionError(f"invalid grouped argv token {token!r}")
        if arity is None:
            arity = len(values)
        elif arity != len(values):
            raise ActionExpansionError("grouped argv alternatives must have equal arity")
        choices.append(values)
    if arity is None:
        return (tuple(argv),)
    return tuple(
        tuple(column[index] if len(column) > 1 else column[0] for column in choices)
        for index in range(arity)
    )
