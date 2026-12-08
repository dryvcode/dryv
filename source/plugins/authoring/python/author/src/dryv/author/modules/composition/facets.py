"""Author-only scope configuration; lowering uses existing canonical scope facets."""

from dataclasses import dataclass

from dryv.author.modules.foundation.core import AuthoringError


@dataclass(frozen=True)
class HttpScope:
    root: str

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
