"""Direct typed enum values; importing these adds no declarations or defaults."""

from authoring_preview.vocabulary import Isolation

READ_COMMITTED = Isolation.READ_COMMITTED
REPEATABLE_READ = Isolation.REPEATABLE_READ
SERIALIZABLE = Isolation.SERIALIZABLE
SNAPSHOT = Isolation.SNAPSHOT

__all__ = ["READ_COMMITTED", "REPEATABLE_READ", "SERIALIZABLE", "SNAPSHOT"]
