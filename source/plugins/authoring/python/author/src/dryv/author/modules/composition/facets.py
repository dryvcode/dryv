"""Author-only scope configuration; lowering uses existing canonical scope facets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.credentials import Credential

if TYPE_CHECKING:
    from dryv.author.modules.persistence.mutation import HttpFailure


@dataclass(frozen=True)
class HttpScope:
    root: str
    # The status of a failure wherever an operation in this scope raises it.
    statuses: tuple[HttpFailure, ...] = ()
    # The proofs a route in this scope accepts.
    auth: tuple[Credential, ...] = ()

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

    def child(
        self,
        path: str,
        *,
        statuses: tuple[HttpFailure, ...] = (),
        auth: tuple[Credential, ...] = (),
    ) -> HttpScope:
        """A nested scope: the paths join, and the child's status of a failure wins."""
        if self.auth and not set(auth) <= set(self.auth):
            raise AuthoringError("A child scope may accept fewer credentials, never a new kind")
        own = {item.raw.failure for item in statuses}
        return HttpScope(
            path if self.root == "/" else self.root + path,
            (*(item for item in self.statuses if item.raw.failure not in own), *statuses),
            auth or self.auth,
        )


@dataclass(frozen=True, kw_only=True)
class AppFacets:
    http: HttpScope | None = None
