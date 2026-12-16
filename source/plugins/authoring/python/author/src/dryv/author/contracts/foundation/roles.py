"""Role words for the concepts that have no role enum of their own."""

from enum import StrEnum


class FieldRole(StrEnum):
    IDENTIFIER = "identifier"
    TITLE = "title"
    BODY = "body"
    LISTED = "listed"
    SEARCHABLE = "searchable"
    SORTABLE = "sortable"
    STATUS = "status"
    OWNER = "owner"
    AUDIT = "audit"
    CONTACT = "contact"
    MONEY = "money"


class PropertyRole(StrEnum):
    IDENTIFIER = "identifier"
    CONTACT = "contact"
    MONEY = "money"
    TIME = "time"
    QUANTITY = "quantity"
    CODE = "code"
    FILE = "file"
    SECRET = "secret"


class FailureRole(StrEnum):
    VALIDATION = "validation"
    CONFLICT = "conflict"
    MISSING = "missing"
    DENIED = "denied"
    LIMIT = "limit"
    UNAVAILABLE = "unavailable"


class GroupRole(StrEnum):
    DOMAIN = "domain"
    PLATFORM = "platform"
    INTEGRATION = "integration"
    SHARED = "shared"
    ADMIN = "admin"


class FeatureRole(StrEnum):
    USER = "user"
    ADMIN = "admin"
    SYSTEM = "system"


class ApplicationRole(StrEnum):
    API = "api"
    WEB = "web"
    MOBILE = "mobile"
    DESKTOP = "desktop"
    CLI = "cli"
    SERVICE = "service"


class QueryRole(StrEnum):
    LOOKUP = "lookup"
    REPORT = "report"
    SEARCH = "search"
    EXPORT = "export"


class ExpressionRole(StrEnum):
    RULE = "rule"
    DEFAULT = "default"
    CHECK = "check"
    CALCULATION = "calculation"


class CostRole(StrEnum):
    """How much an operation or a read costs to run; one or the other."""

    CHEAP = "cheap"
    COSTLY = "costly"


CHEAP = CostRole.CHEAP
COSTLY = CostRole.COSTLY
