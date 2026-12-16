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
        self._owner.timeout(seconds)
        return self

    def retry(self, *, max_attempts: int, backoff: Any = None) -> Scope:
        self._owner.retry(max_attempts=max_attempts, backoff=backoff)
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
        """The HTTP scope this group's routes use; only a group takes one."""
        setter = getattr(self._owner, "_scope_http", None)
        if setter is None:
            raise AuthoringError("An HTTP scope is set on a group")
        setter(value)
        return self

    def storage(self, value: StorageScope) -> Scope:
        """The store or namespace this group's declarations use."""
        setter = getattr(self._owner, "_scope_storage", None)
        if setter is None:
            raise AuthoringError("A storage scope is set on a group")
        setter(value)
        return self
