"""Author-only scope configuration; lowering uses existing canonical scope facets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.persistence.mutation import HttpFailure


@dataclass(frozen=True)
class HttpScope:
    root: str
    # The status of a failure wherever an operation in this scope raises it.
    statuses: tuple[HttpFailure, ...] = ()

    def __post_init__(self) -> None:
        if (
            not self.root.startswith("/")
            or "?" in self.root
            or "#" in self.root
            or (self.root != "/" and self.root.endswith("/"))
            or "//" in self.root
        ):
            raise AuthoringError(
                "HTTP scope root must be an absolute path without query, fragment, empty segments or trailing slash"
            )


@dataclass(frozen=True, kw_only=True)
class AppFacets:
    http: HttpScope | None = None
