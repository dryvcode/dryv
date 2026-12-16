from __future__ import annotations

from typing import ClassVar

from pydantic import Field, model_validator

from .common import RoledMetadata
from .refs import GroupRef, PolicyRef
from .scopes import ScopeFacets


class Group(RoledMetadata):
    """One semantic scope shared by canonical declarations."""

    role_words: ClassVar[frozenset[str]] = frozenset(
        {"domain", "platform", "integration", "shared", "admin"}
    )

    parent: GroupRef | None = None
    # One abstract parent of the same kind; a base owns no declarations.
    extends: GroupRef | None = None
    abstract: bool = False
    description: str | None = None
    policies: list[PolicyRef] = Field(default_factory=list)
    facets: ScopeFacets | None = None

    @model_validator(mode="after")
    def normalize_refs(self) -> Group:
        policies = {item.ref: item for item in self.policies}
        object.__setattr__(self, "policies", [policies[ref] for ref in sorted(policies)])
        return self
