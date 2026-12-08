"""Fixed authoring choices with existing canonical wire values."""

from enum import StrEnum
from typing import TypeVar

from dryv.author.contracts.diagnostics import AuthoringError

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


class Filter(StrEnum):
    EQUAL = "equal"
    NOT_EQUAL = "not-equal"
    IN = "in"
    NOT_IN = "not-in"
    CONTAINS = "contains"
    PREFIX = "starts-with"
    ENDS_WITH = "ends-with"
    GREATER_THAN = "greater-than"
    GREATER_THAN_OR_EQUAL = "greater-than-or-equal"
    LESS_THAN = "less-than"
    LESS_THAN_OR_EQUAL = "less-than-or-equal"
    BETWEEN = "between"
    BEFORE = "before"
    AFTER = "after"
    IS_NULL = "is-null"
    IS_NOT_NULL = "is-not-null"
    EXISTS = "exists"
    NOT_EXISTS = "not-exists"
    CONTAINS_ANY = "contains-any"
    CONTAINS_ALL = "contains-all"
    IS_EMPTY = "is-empty"
    IS_NOT_EMPTY = "is-not-empty"


class FilterSet(StrEnum):
    ALL = "*"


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


class PolicyRole(StrEnum):
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    OWNERSHIP = "ownership"
    RATE = "rate"
    FEATURE_FLAG = "feature-flag"


class Selection(StrEnum):
    DEFAULT = "default"
    OPTIONAL = "optional"
    NEVER = "never"
