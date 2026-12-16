"""The role words each kind of concept accepts, as a `roles` list on its declaration."""

# How much a read or an operation costs to run; a concept is cheap or costly, never both.
COST_ROLES = frozenset({"cheap", "costly"})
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
    | COST_ROLES
)
POLICY_ROLES = frozenset({"authentication", "authorization", "ownership", "rate", "feature-flag"})
PROPERTY_ROLES = frozenset(
    {"identifier", "contact", "money", "time", "quantity", "code", "file", "secret"}
)
QUERY_ROLES = frozenset({"lookup", "report", "search", "export"} | COST_ROLES)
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


def merge_roles(base: list[str] | None, child: list[str] | None) -> list[str] | None:
    """Role words add up through a base; the child's cost replaces the base's."""
    kept = [
        role
        for role in (base or [])
        if not (role in COST_ROLES and any(item in COST_ROLES for item in child or []))
    ]
    merged: list[str] = sorted({*kept, *(child or [])})
    return merged or None
