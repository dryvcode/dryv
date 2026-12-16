"""Metadata operations on owned behavior handles; native declarations stay in the adapter."""

from typing import Self

from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.behavior.behavior import FailureDeclaration, PolicyDeclaration
from dryv.author.modules.behavior.expressions import ExpressionDeclaration
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.foundation.metadata import explanation_kind


class BehaviorMetadata:
    ref: Ref

    def _metadata(self) -> FailureDeclaration | PolicyDeclaration | ExpressionDeclaration:
        declaration = self.ref.declaration
        if not isinstance(
            declaration, (FailureDeclaration, PolicyDeclaration, ExpressionDeclaration)
        ):
            raise AuthoringError("Expected an owned policy, failure or expression declaration")
        return declaration

    def description(self, value: str) -> Self:
        self._metadata().description(value)
        return self

    def tags(self, *values: str) -> Self:
        self._metadata().tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        self._metadata().roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        self._metadata().notes(explanation_kind(kind), text)
        return self
