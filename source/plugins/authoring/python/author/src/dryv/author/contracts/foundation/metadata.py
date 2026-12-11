"""Author-facing metadata definitions, independent of snapshot serialization."""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, TypeAlias

from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.contracts.foundation.common import ExplanationKind as WireExplanationKind


class ExplanationKind(StrEnum):
    INFO = "info"
    HINT = "hint"
    SECURITY = "security"
    USAGE = "usage"
    IMPLEMENTATION = "implementation"
    WARNING = "warning"
    EXAMPLE = "example"


KindChoice: TypeAlias = ExplanationKind | WireExplanationKind


@dataclass(frozen=True)
class Explanation:
    Kind: ClassVar[type[ExplanationKind]] = ExplanationKind
    kind: ExplanationKind
    text: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ExplanationKind):
            raise AuthoringError("Explanation kind requires an Explanation.Kind member")
        if not isinstance(self.text, str) or not self.text.strip():
            raise AuthoringError("Explanation text must not be empty")
