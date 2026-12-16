"""The role words each kind of concept accepts, as a `roles` list on its declaration."""

EVENT_ROLES = frozenset({"domain", "integration", "notification"})
FAILURE_ROLES = frozenset({"validation", "conflict", "missing", "denied", "limit", "unavailable"})
FIELD_ROLES = frozenset(
    {
        "identifier",
        "title",
        "body",
        "listed",
        "searchable",
        "sortable",
        "status",
        "owner",
        "audit",
        "contact",
        "money",
    }
)
OPERATION_ROLES = frozenset(
    {"create", "update", "delete", "detail", "list", "search", "validate", "transform", "action"}
)
POLICY_ROLES = frozenset({"authentication", "authorization", "ownership", "rate", "feature-flag"})
PROPERTY_ROLES = frozenset(
    {"identifier", "contact", "money", "time", "quantity", "code", "file", "secret"}
)
QUERY_ROLES = frozenset({"lookup", "report", "search", "export"})
SCHEMA_ROLES = frozenset(
    {
        "entity",
        "value",
        "request",
        "response",
        "command",
        "find",
        "filter",
        "event",
        "view-model",
        "config",
    }
)
VIEW_ROLES = frozenset({"list", "detail", "form", "dashboard", "wizard", "search"})
WORKFLOW_ROLES = frozenset({"saga", "process", "approval", "scheduled"})
