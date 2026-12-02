from __future__ import annotations

from pydantic import Field, field_validator, model_validator

from .common import ContractModel
from .refs import StoreRef


class HttpScope(ContractModel):
    """HTTP path root contributed by one semantic scope."""

    root: str = Field(min_length=1)

    @field_validator("root")
    @classmethod
    def validate_root(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("HTTP scope root must start with '/'")
        if "?" in value or "#" in value:
            raise ValueError("HTTP scope root must not contain query or fragment syntax")
        if value != "/" and value.endswith("/"):
            raise ValueError("HTTP scope root must not end with '/' unless it is the root path")
        if "//" in value:
            raise ValueError("HTTP scope root must not contain empty path segments")
        return value


class StorageScope(ContractModel):
    """Storage defaults a group gives the persisted schemas it owns."""

    store: StoreRef | None = None
    namespace: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")

    @model_validator(mode="after")
    def require_default(self) -> StorageScope:
        if self.namespace is None and self.store is None:
            raise ValueError("storage scope requires a namespace or store default")
        return self


class ScopeFacets(ContractModel):
    """Facet semantics contributed by an application or group scope."""

    http: HttpScope | None = None
    storage: StorageScope | None = None
