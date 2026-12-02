from __future__ import annotations

from pydantic import Field, model_validator

from .common import SemanticMetadata
from .refs import GroupRef, PolicyRef
from .scopes import ScopeFacets


class Group(SemanticMetadata):
    """One semantic scope shared by canonical declarations."""

    parent: GroupRef | None = None
    description: str | None = None
    policies: list[PolicyRef] = Field(default_factory=list)
    facets: ScopeFacets | None = None

    @model_validator(mode="after")
    def normalize_refs(self) -> Group:
        policies = {item.ref: item for item in self.policies}
        object.__setattr__(self, "policies", [policies[ref] for ref in sorted(policies)])
        return self
