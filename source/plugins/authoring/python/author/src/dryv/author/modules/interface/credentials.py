"""Credentials an HTTP scope accepts and a route issues."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts import HttpCredentialState


@dataclass(frozen=True)
class Credential:
    state: HttpCredentialState


def Cookie(
    name: str,
    *,
    maxage: int | None = None,
    samesite: Literal["lax", "strict", "none"] = "lax",
) -> Credential:
    """An HTTP-only, secure cookie; `maxage` is in seconds."""
    return Credential(
        HttpCredentialState(kind="cookie", name=name, max_age=maxage, same_site=samesite)
    )


def Bearer() -> Credential:
    return Credential(HttpCredentialState(kind="bearer"))
