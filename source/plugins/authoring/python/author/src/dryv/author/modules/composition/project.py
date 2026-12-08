"""Typed project authoring construction."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Self

from dryv.author.contracts import AuthorState, StoreState
from dryv.author.modules.composition.app import App, _App
from dryv.author.modules.composition.composition import AppDeclaration, ProjectDeclaration
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.stores import Store, Stores, members


class Project:
    def __new__(cls, name: str) -> Project:
        return object.__new__(_Project)

    def __init__(self, name: str) -> None:
        raise NotImplementedError

    def stores(
        self, values: type[Stores], *collections: type[Stores], default: Store | None = None
    ) -> Self:
        raise NotImplementedError

    def info(self, *, title: str, version: str = "0.1.0", description: str | None = None) -> Self:
        raise NotImplementedError

    def apps(self, *values: App) -> Self:
        raise NotImplementedError

    def snapshot(self) -> AuthorState:
        raise NotImplementedError


class _Project(ProjectDeclaration, Project):
    def info(self, *, title: str, version: str = "0.1.0", description: str | None = None) -> Self:
        super().info(title=title, version=version, description=description)
        return self

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.authored_apps: list[_App] = []
        self.authored_stores: list[Store] = []
        self.default_store: Store | None = None

    def stores(
        self,
        values: type[Stores] | Mapping[str, StoreState],
        *collections: type[Stores],
        default: Store | None = None,
    ) -> Self:
        if isinstance(values, Mapping):
            raise AuthoringError("Use authored store collections")
        for collection in (values, *collections):
            for item in members(collection):
                prior = next((s for s in self.authored_stores if s.name == item.name), None)
                if prior is not None and prior is not item:
                    raise AuthoringError(f"Conflicting store declarations: {item.name}")
                if prior is None:
                    self.authored_stores.append(item)
                    self._store_definitions[item.name] = item.definition
        if default is not None:
            if self.default_store is not None and self.default_store is not default:
                raise AuthoringError("Conflicting project defaults")
            self.default_store = default
        return self

    def apps(self, *values: AppDeclaration | App) -> Self:
        for value in values:
            if not isinstance(value, _App):
                raise AuthoringError("Projects require authored applications")
            if value not in self.authored_apps:
                self.authored_apps.append(value)
        super().apps(*self.authored_apps)
        return self

    def snapshot(self) -> AuthorState:
        from dryv.author.modules.composition.graph import capture_applications

        if not self.authored_apps:
            raise AuthoringError("Project must compose at least one application")
        return capture_applications(
            self._key,
            self._info,
            None,
            tuple(self.authored_apps),
            tuple(self.authored_stores),
            self.default_store,
        )


project = Project
