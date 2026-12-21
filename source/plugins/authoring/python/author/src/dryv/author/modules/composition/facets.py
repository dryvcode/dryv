"""Author-only scope configuration; lowering uses existing canonical scope facets."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.credentials import Credential

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Policy
    from dryv.author.modules.interface.facets import QueryStyle, Representation, Request
    from dryv.author.modules.persistence.mutation import HttpFailure


@dataclass(frozen=True)
class HttpScope:
    root: str
    # The status of a failure wherever an operation in this scope raises it.
    statuses: tuple[HttpFailure, ...] = ()
    # The proofs a route in this scope accepts.
    auth: tuple[Credential, ...] = ()
    # Placements every route that names this scope inherits.
    input: Request | None = None
    # The success status by method when a route writes none, for example (("POST", 201),).
    success: tuple[tuple[str, int], ...] | Mapping[str, int] = ()
    # The status when an operation answers with no body.
    empty: int | None = None
    # The policy that confirms every address value this scope's placements put in the path.
    confirms: Policy[Any] | None = None
    # Where a page's next cursor travels: "body" (default) or "link-header".
    paging: Literal["body", "link-header"] | None = None
    # How the query string carries arrays, objects and dates on every route in this scope.
    style: QueryStyle | None = None
    # How request bodies travel on a route that names none, for example MULTIPART.
    req: Representation | None = None
    # Placements of the parent scopes, outermost first. Set by child(), not written by hand.
    inherited: tuple[Request, ...] = ()

    @property
    def inputs(self) -> tuple[Request, ...]:
        """Every placement a route in this scope inherits, outermost scope first."""
        return (*self.inherited, *(() if self.input is None else (self.input,)))

    def __post_init__(self) -> None:
        pairs = dict(self.success)
        normalized = tuple((str(method).upper(), int(code)) for method, code in pairs.items())
        object.__setattr__(self, "success", normalized)
        for method, code in normalized:
            if method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"}:
                raise AuthoringError(
                    f"Unknown HTTP method {method!r} in a scope's success statuses"
                )
            if not 100 <= code <= 599:
                raise AuthoringError("A scope's success status must be between 100 and 599")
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
        address: str,
        *,
        statuses: tuple[HttpFailure, ...] = (),
        auth: tuple[Credential, ...] = (),
        input: Request | None = None,
        path: Any = None,
        query: Any = None,
        headers: Any = None,
        cookies: Any = None,
        success: Mapping[str, int] | None = None,
        empty: int | None = None,
        style: QueryStyle | None = None,
        paging: Literal["body", "link-header"] | None = None,
        confirms: Policy[Any] | None = None,
        req: Representation | None = None,
    ) -> HttpScope:
        """A nested scope: the paths join, its placements add to its parent's, and the child's
        status of a failure, success status or empty status wins.

        `path=OrgPath` (or `query=`, `headers=`, `cookies=`) names a schema of address or request
        values. Every operation under the scope lists that same schema in its input; none is
        added for it (`ir.http.inherited_field_unknown`).
        """
        if any(item is not None for item in (path, query, headers, cookies)):
            from dryv.author.modules.interface.facets import Request

            if input is not None:
                raise AuthoringError(
                    "Write a scope's placements as keywords or as input=, not both"
                )
            input = Request(path=path, query=query, headers=headers, cookies=cookies)
        if self.auth and not set(auth) <= set(self.auth):
            raise AuthoringError("A child scope may accept fewer credentials, never a new kind")
        own = {item.raw.failure for item in statuses}
        return HttpScope(
            address if self.root == "/" else self.root + address,
            (*(item for item in self.statuses if item.raw.failure not in own), *statuses),
            auth or self.auth,
            input,
            tuple({**dict(self.success), **dict(success or {})}.items()),
            self.empty if empty is None else empty,
            paging=paging or self.paging,
            confirms=confirms or self.confirms,
            style=self.style.merged(style)
            if self.style is not None and style is not None
            else (style or self.style),
            req=req or self.req,
            inherited=self.inputs,
        )

    def success_status(self, method: str) -> int | None:
        return dict(self.success).get(method)


@dataclass(frozen=True, kw_only=True)
class AppFacets:
    http: HttpScope | None = None
