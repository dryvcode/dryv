"""Direct typed enum values; importing these adds no declarations or defaults."""

from dryv.author.contracts.foundation.vocabulary import SchemaRole

ENTITY = SchemaRole.ENTITY
VALUE = SchemaRole.VALUE
REQUEST = SchemaRole.REQUEST
RESPONSE = SchemaRole.RESPONSE
COMMAND = SchemaRole.COMMAND
QUERY = SchemaRole.QUERY
FILTER = SchemaRole.FILTER
EVENT = SchemaRole.EVENT
VIEW_MODEL = SchemaRole.VIEW_MODEL
CONFIG = SchemaRole.CONFIG

__all__ = [
    "COMMAND",
    "CONFIG",
    "ENTITY",
    "EVENT",
    "FILTER",
    "QUERY",
    "REQUEST",
    "RESPONSE",
    "VALUE",
    "VIEW_MODEL",
]
