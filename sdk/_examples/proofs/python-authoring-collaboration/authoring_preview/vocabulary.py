"""Fixed authoring choices with existing canonical wire values."""

from enum import StrEnum
from typing import TypeVar

from dryv_author import AuthoringError

Choice = TypeVar("Choice", bound=StrEnum)


def require_choice(value: object, expected: type[Choice]) -> Choice:
    if not isinstance(value, expected):
        raise AuthoringError(f"Expected a {expected.__name__} value")
    return value


class Participation(StrEnum):
    PARTICIPANT = "participant"
    FORBIDDEN = "forbidden"


class Isolation(StrEnum):
    READ_COMMITTED = "read-committed"
    REPEATABLE_READ = "repeatable-read"
    SERIALIZABLE = "serializable"
    SNAPSHOT = "snapshot"


class SchemaRole(StrEnum):
    ENTITY = "entity"
    VALUE = "value"
    REQUEST = "request"
    RESPONSE = "response"
    COMMAND = "command"
    QUERY = "query"
    FILTER = "filter"
    EVENT = "event"
    VIEW_MODEL = "view-model"
    CONFIG = "config"


class StringFilter(StrEnum):
    EQUAL = "equal"
    CONTAINS = "contains"
    PREFIX = "prefix"


class ProjectionPurpose(StrEnum):
    READ = "read"
    CREATE = "create"
    EDIT = "edit"
    QUERY = "query"
    CUSTOM = "custom"


class OperationRole(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    DETAIL = "detail"
    LIST = "list"
    SEARCH = "search"
    VALIDATE = "validate"
    TRANSFORM = "transform"
    ACTION = "action"
