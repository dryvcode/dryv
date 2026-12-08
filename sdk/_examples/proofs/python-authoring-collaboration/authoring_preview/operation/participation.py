"""Direct typed enum values; importing these adds no declarations or defaults."""

from authoring_preview.vocabulary import Participation

PARTICIPANT = Participation.PARTICIPANT
FORBIDDEN = Participation.FORBIDDEN

__all__ = ["FORBIDDEN", "PARTICIPANT"]
