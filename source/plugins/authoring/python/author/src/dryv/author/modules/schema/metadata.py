"""Validate registration metadata before claiming a schema identity."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TypeAlias

from dryv.author.contracts import CanonicalValue
from dryv.author.contracts.foundation.metadata import Explanation
from dryv.author.modules.foundation.core import normalize_tags, require_text
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.values import canonical_literal
from dryv.author.modules.schema.schemas import SchemaDeclaration

SchemaExample: TypeAlias = CanonicalValue | Mapping[str, CanonicalValue]


@dataclass(frozen=True)
class SchemaMetadata:
    description: str | None
    tags: tuple[str, ...]
    explanations: tuple[Explanation, ...]
    examples: tuple[SchemaExample, ...]
    _examples: tuple[CanonicalValue, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.description is not None:
            require_text(self.description, "schema description")
        if self.tags:
            normalize_tags(self.tags, "schema tags")
        for explanation in self.explanations:
            explanation_kind(explanation.kind)
            require_text(explanation.text, "schema explanation")
        object.__setattr__(
            self,
            "_examples",
            tuple(
                canonical_literal(dict(item) if isinstance(item, Mapping) else item)
                for item in self.examples
            ),
        )

    def apply(self, declaration: SchemaDeclaration) -> None:
        if self.description is not None:
            declaration.description(self.description)
        if self.tags:
            declaration.tags(*self.tags)
        for explanation in self.explanations:
            declaration.explain(explanation_kind(explanation.kind), explanation.text)
        if self._examples:
            declaration.examples(*self._examples)
