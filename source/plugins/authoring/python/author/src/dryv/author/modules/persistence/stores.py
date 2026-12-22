"""Authored store declarations and snapshot-local default resolution."""

from __future__ import annotations

from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import _App

from dryv.author.contracts import DeclRef, StoreReferenceState, StoreState
from dryv.author.modules.composition.composition import store as _store
from dryv.author.modules.composition.facets import HttpScope
from dryv.author.modules.composition.registration import user_origin
from dryv.author.modules.foundation.core import AuthoringError, require_scoped_key


class Stores:
    def __init_subclass__(cls) -> None:
        if cls.__bases__ != (Stores,):
            raise AuthoringError("Store collection inheritance is unsupported")

    def __new__(cls) -> Self:
        raise TypeError("Store collections are declarations, not instances")


class Store:
    def __init__(
        self,
        name: str,
        *,
        description: str | None = None,
        extensions: Sequence[str] = (),
        namespace_descriptions: Mapping[str, str] | None = None,
        execution_namespace: str | None = None,
    ) -> None:
        self.name = require_scoped_key(name, "store name")
        self.definition: StoreState = _store(
            description=description,
            extensions=extensions,
            namespace_descriptions=namespace_descriptions,
            execution_namespace=execution_namespace,
        )
        self.origin = user_origin()
        self.owner: type[Stores] | None = None

    def __set_name__(self, owner: type[Stores], name: str) -> None:
        if self.owner is not None:
            raise AuthoringError("A store declaration cannot be reused")
        self.owner = owner


def members(collection: type[Stores]) -> tuple[Store, ...]:
    if collection.__bases__ != (Stores,):
        raise AuthoringError("Stores require a direct Stores collection")
    return tuple(item for item in vars(collection).values() if isinstance(item, Store))


@dataclass(frozen=True, kw_only=True)
class StorageScope:
    store: Store | None = None
    namespace: str | None = None


@dataclass(frozen=True, kw_only=True)
class GroupFacets:
    http: HttpScope | None = None
    storage: StorageScope | None = None


@dataclass(frozen=True)
class GroupScope:
    identity: DeclRef
    parent: DeclRef | None
    explicit: Store | None


@dataclass(frozen=True)
class AppScope:
    identity: DeclRef
    stores: tuple[Store, ...]
    default: Store | None
    groups: tuple[DeclRef, ...]


class Resolution:
    def __init__(
        self,
        apps: tuple[AppScope, ...],
        groups: tuple[GroupScope, ...],
        applications: tuple[_App, ...] = (),
    ) -> None:
        self.applications = applications
        self.apps = {app.identity: app for app in apps}
        self.groups = {group.identity: group for group in groups}
        self.stores: dict[str, Store] = {}
        for app in apps:
            for store in app.stores:
                prior = self.stores.get(store.name)
                if prior is not None and prior is not store:
                    raise AuthoringError(f"Conflicting store declarations: {store.name}")
                self.stores[store.name] = store
            if app.default is not None and not any(app.default is item for item in app.stores):
                raise AuthoringError("Default store is not composed in this app")
        # Eagerly validate shared-group interpretations, independent of capture order.
        for group in groups:
            self.group_default(group.identity)

    def app_default(self, identity: DeclRef) -> Store | None:
        app = self.apps[identity]
        return (
            app.default
            if app.default is not None
            else app.stores[0]
            if len(app.stores) == 1
            else None
        )

    def named(self, store: Store, group: DeclRef | None = None) -> str:
        if self.stores.get(store.name) is not store:
            raise AuthoringError(f"Store {store.name!r} is not composed")
        if group is not None:
            for app in self.apps.values():
                if group in app.groups and not any(store is item for item in app.stores):
                    raise AuthoringError(
                        f"Store {store.name!r} is not composed in an app using this group"
                    )
        return store.name

    def group_default(
        self, identity: DeclRef, seen: frozenset[DeclRef] = frozenset()
    ) -> Store | None:
        if identity in seen:
            raise AuthoringError("Group parent cycle")
        group = self.groups.get(identity)
        if group is None:
            raise AuthoringError("Group parent is not composed")
        if group.explicit is not None:
            self.named(group.explicit, identity)
            return group.explicit
        if group.parent is not None:
            inherited = self.group_default(group.parent, seen | {identity})
            if inherited is not None:
                return inherited
        candidates = {
            self.app_default(app.identity) for app in self.apps.values() if identity in app.groups
        }
        if len(candidates) > 1:
            raise AuthoringError(
                "Shared group has conflicting app defaults; declare a group storage default"
            )
        return next(iter(candidates), None)

    def target(self, group: DeclRef | None, explicit: Store | None) -> str:
        if explicit is not None:
            return self.named(explicit, group)
        default = None if group is None else self.group_default(group)
        if default is None:
            raise AuthoringError(
                "Store reference requires an explicit store or an unambiguous default"
            )
        return self.named(default, group)


_current: ContextVar[Resolution | None] = ContextVar("dryv.author.snapshot", default=None)


def current() -> Resolution:
    resolution = _current.get()
    if resolution is None:
        raise AuthoringError("Store defaults require an app or project snapshot")
    return resolution


@contextmanager
def resolving(resolution: Resolution) -> Generator[None, None, None]:
    token = _current.set(resolution)
    try:
        yield
    finally:
        _current.reset(token)


def reference(store: Store, group: DeclRef | None = None) -> StoreReferenceState:
    return StoreReferenceState(ref=f"#/stores/{current().named(store, group)}")
