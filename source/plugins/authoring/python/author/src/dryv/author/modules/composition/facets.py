"""Author-only scope configuration; lowering uses existing canonical scope facets."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Literal

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.credentials import Credential

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Policy
    from dryv.author.modules.interface.facets import QueryStyle, Representation, Request
    from dryv.author.modules.persistence.mutation import HttpFailure


def normalize_statuses(value: object) -> tuple[HttpFailure, ...]:
    """Failure statuses as rich `map_failure(...)` entries.

    Accepts a mapping of declared failure to status (`{NotFound: 404}`), a sequence of
    `map_failure(...)` entries, `(failure, status)` pairs, or any mix of the last two.
    """
    from dryv.author.modules.behavior.handles import Failure
    from dryv.author.modules.persistence.mutation import HttpFailure, map_failure

    if value is None:
        return ()
    if isinstance(value, Mapping):
        entries: list[object] = list(value.items())
    elif isinstance(value, (HttpFailure, Failure)) or not isinstance(value, Iterable):
        raise AuthoringError(
            "Failure statuses are a mapping {Failure: status} or a sequence of map_failure(...)"
        )
    else:
        entries = list(value)
    result: list[HttpFailure] = []
    seen: set[object] = set()
    for entry in entries:
        if isinstance(entry, HttpFailure):
            item = entry
        elif isinstance(entry, tuple) and len(entry) in (2, 3) and isinstance(entry[0], Failure):
            code = entry[1]
            if isinstance(code, HTTPStatus):
                code = int(code)
            if type(code) is not int or not 100 <= code <= 599:
                raise AuthoringError(
                    "An HTTP failure status must be an integer between 100 and 599"
                )
            item = map_failure(entry[0], code, *(entry[2:]))
        else:
            raise AuthoringError(
                f"Not a failure status entry: {entry!r}; write {{Failure: 404}} or map_failure(Failure, 404)"
            )
        slot = item.raw.failure
        if slot in seen:
            raise AuthoringError("A scope maps each failure to one status")
        seen.add(slot)
        result.append(item)
    return tuple(result)


@dataclass(frozen=True)
class HttpScope:
    root: str
    # The status of a failure wherever an operation in this scope raises it.
    statuses: tuple[HttpFailure, ...] | Mapping[Any, int] = ()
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
    res: Representation | None = None
    errors: Representation | None = None
    inherited_policies: tuple[Policy[Any] | None, ...] = ()

    @property
    def confirmations(self) -> tuple[Policy[Any] | None, ...]:
        inherited = self.inherited_policies or (self.confirms,) * len(self.inherited)
        return (*inherited, *(() if self.input is None else (self.confirms,)))

    @property
    def inputs(self) -> tuple[Request, ...]:
        """Every placement a route in this scope inherits, outermost scope first."""
        return (*self.inherited, *(() if self.input is None else (self.input,)))

    def __post_init__(self) -> None:
        object.__setattr__(self, "statuses", normalize_statuses(self.statuses))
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
        statuses: tuple[HttpFailure, ...] | Mapping[Any, int] = (),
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
        res: Representation | None = None,
        errors: Representation | None = None,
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
        statuses = normalize_statuses(statuses)
        own = {item.raw.failure for item in statuses}
        return HttpScope(
            self.root.rstrip("/") + address or "/",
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
            res=res or self.res,
            errors=errors or self.errors,
            inherited=self.inputs,
            inherited_policies=self.confirmations,
        )

    def scope(self, address: str = "", **settings: Any) -> HttpScope:
        """A nested scope, written `API.scope("/organizations/{organization_id}", path=OrgPath)`.

        The same as `child`; an empty address keeps this scope's root and adds only settings.
        """
        return self.child(address, **settings)

    def under(self, parent: HttpScope | None) -> HttpScope:
        """Combine independently attached settings, preserving the source of every placement."""
        if parent is None or self is parent:
            return self
        merged = parent.child(
            local_root(parent.root, self.root),
            statuses=self.statuses,
            auth=self.auth,
            input=self.input,
            success=dict(self.success),
            empty=self.empty,
            style=self.style,
            paging=self.paging,
            confirms=self.confirms,
            req=self.req,
            res=self.res,
            errors=self.errors,
        )
        extra = [
            (part, policy)
            for part, policy in zip(self.inherited, self.confirmations, strict=False)
            if not any(part is existing for existing in parent.inputs)
        ]
        return replace(
            merged,
            inherited=(*parent.inputs, *(part for part, _ in extra)),
            inherited_policies=(*parent.confirmations, *(policy for _, policy in extra)),
        )

    def success_status(self, method: str) -> int | None:
        return dict(self.success).get(method)


def local_root(parent: str, root: str) -> str:
    """The part of a nested scope not already supplied by its owner."""
    if root == parent or root == "/":
        return ""
    return root[len(parent) :] if root.startswith(parent + "/") else root


@dataclass(frozen=True, kw_only=True)
class AppFacets:
    http: HttpScope | None = None
