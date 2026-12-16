"""Note labels and the `Note` value: `notes = [Note(WARNING, "Deleting a draft deletes its revisions.")]`."""

from dryv.author.contracts.foundation.metadata import Note as Note
from dryv.author.contracts.foundation.metadata import NoteLabel as NoteLabel

SUMMARY = NoteLabel.SUMMARY
EXPLANATION = NoteLabel.EXPLANATION
NOTE = NoteLabel.NOTE
WARNING = NoteLabel.WARNING
IMPORTANT = NoteLabel.IMPORTANT
ADVICE = NoteLabel.ADVICE
COMMENT = NoteLabel.COMMENT
EXAMPLE = NoteLabel.EXAMPLE
SECURITY = NoteLabel.SECURITY
USAGE = NoteLabel.USAGE
IMPLEMENTATION = NoteLabel.IMPLEMENTATION

__all__ = [
    "ADVICE",
    "COMMENT",
    "EXAMPLE",
    "EXPLANATION",
    "IMPLEMENTATION",
    "IMPORTANT",
    "NOTE",
    "SECURITY",
    "SUMMARY",
    "USAGE",
    "WARNING",
    "Note",
    "NoteLabel",
]
