"""Author-facing metadata definitions, independent of snapshot serialization."""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, TypeAlias

from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.contracts.foundation.common import NoteLabel as WireNoteLabel


class NoteLabel(StrEnum):
    SUMMARY = "summary"
    EXPLANATION = "explanation"
    NOTE = "note"
    WARNING = "warning"
    IMPORTANT = "important"
    ADVICE = "advice"
    COMMENT = "comment"
    EXAMPLE = "example"
    SECURITY = "security"
    USAGE = "usage"
    IMPLEMENTATION = "implementation"


KindChoice: TypeAlias = NoteLabel | WireNoteLabel


@dataclass(frozen=True)
class Note:
    Kind: ClassVar[type[NoteLabel]] = NoteLabel
    kind: NoteLabel
    text: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, NoteLabel):
            raise AuthoringError("Note kind requires an Note.Kind member")
        if not isinstance(self.text, str) or not self.text.strip():
            raise AuthoringError("Note text must not be empty")
