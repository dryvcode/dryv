"""The shared settings of an app, group or feature, written as `docs.scope.timeout(...)`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.composition.facets import HttpScope
    from dryv.author.modules.persistence.stores import StorageScope


class Scope:
    """One place for what a scope sets; the closest scope wins for a single setting."""

    def __init__(self, owner: Any) -> None:
        self._owner = owner

    def authenticated(self, value: bool = True) -> Scope:
        self._owner.authenticated(value)
        return self

    def delivery(self, value: Any) -> Scope:
        self._owner.delivery(value)
        return self

    def timeout(self, seconds: Any) -> Scope:
        # A shared Timeout value carries its duration.
        self._owner.timeout(getattr(seconds, "duration", seconds))
        return self

    def retry(
        self,
        setting: Any = None,
        *,
        max_attempts: int | None = None,
        backoff: Any = None,
        growth: Any = None,
        ceiling: Any = None,
        deadline: Any = None,
    ) -> Scope:
        """A shared `Retry(...)` value, or `max_attempts=` with an optional `backoff=`."""
        if setting is not None:
            if any(v is not None for v in (max_attempts, backoff, growth, ceiling, deadline)):
                raise AuthoringError("retry takes a Retry value or its arguments, not both")
            state = setting.state()
            max_attempts, backoff = state.max_attempts, state.backoff
            growth, ceiling, deadline = state.growth, state.ceiling, state.deadline
        if max_attempts is None:
            raise AuthoringError("retry needs max_attempts or a Retry value")
        self._owner.retry(
            max_attempts=max_attempts,
            backoff=backoff,
            growth=growth,
            ceiling=ceiling,
            deadline=deadline,
        )
        return self

    def rpc(self, value: Any) -> Scope:
        self._owner.rpc(value)
        return self

    def unknown(self, policy: Any) -> Scope:
        self._owner.unknown_properties(policy)
        return self

    def policies(self, *values: Any) -> Scope:
        self._owner.policies(*values)
        return self

    def tags(self, *values: str) -> Scope:
        self._owner.tags(*values)
        return self

    def roles(self, *values: str) -> Scope:
        self._owner.roles(*values)
        return self

    def http(self, value: HttpScope) -> Scope:
        """Shared HTTP settings on an application, group or feature."""
        setter = getattr(self._owner, "_scope_http", None)
        if setter is None:
            raise AuthoringError("An HTTP scope needs an app, group or feature")
        setter(value)
        return self

    def storage(self, value: StorageScope) -> Scope:
        """The store or namespace this group's declarations use."""
        setter = getattr(self._owner, "_scope_storage", None)
        if setter is None:
            raise AuthoringError("A storage scope is set on a group")
        setter(value)
        return self
