"""Keep user locations while an experimental facade delegates to the existing SDK."""

from __future__ import annotations

import inspect
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dryv.author import SchemaDeclaration

    from .foundation import Schema
    from .stores import GroupFacets, GroupScope

from dryv.author import FeatureDeclaration, GroupDeclaration, Ref
from dryv.author.core import Declaration
from dryv.author.state import (
    DeclarationIdentity,
    GroupState,
    RegistryName,
    ScopeFacetsState,
    SourceLocation,
    StorageScopeState,
)


def user_origin() -> SourceLocation | None:
    frame = inspect.currentframe()
    package = Path(__file__).resolve().parent
    try:
        while frame is not None:
            path = Path(frame.f_code.co_filename).resolve()
            if not path.is_relative_to(package):
                return SourceLocation(path=str(path), line=frame.f_lineno)
            frame = frame.f_back
        return None
    finally:
        del frame


class SourceGroup(GroupDeclaration):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._origin = user_origin()
        self.scope_facets: GroupFacets | None = None
        self.schemas_by_class: dict[type[Schema], SchemaDeclaration] = {}
        self.origins: dict[DeclarationIdentity, SourceLocation | None] = {}

    def register(
        self,
        registry: RegistryName,
        name: str,
        declaration: Declaration,
        owner: FeatureDeclaration | None = None,
    ) -> Ref:
        registered = (
            self._register(registry, {name: declaration})
            if owner is None
            else self._register_owned(registry, {name: declaration}, owner)
        )
        self.record(declaration)
        return registered[name]

    def record(self, declaration: Declaration) -> None:
        self.origins[declaration.identity] = user_origin()

    def entries(self) -> list[tuple[RegistryName, str, Declaration, SourceLocation | None]]:
        return [
            (registry, name, declaration, self.origins.get(declaration.identity, origin))
            for registry, name, declaration, origin in super().entries()
        ]

    def scope(self) -> GroupScope:
        from .stores import GroupScope

        return GroupScope(
            self.ref(),
            None if self._parent is None else self._parent.ref(),
            None
            if self.scope_facets is None or self.scope_facets.storage is None
            else self.scope_facets.storage.store,
        )

    def to_state(self) -> GroupState:
        from .stores import current, reference

        state = super().to_state()
        store = current().group_default(self.ref())
        # Materialize the selected default using the existing canonical group facet.
        if store is not None:
            state = replace(
                state,
                facets=ScopeFacetsState(
                    storage=StorageScopeState(
                        store=reference(store, self.ref()),
                        namespace=None
                        if self.scope_facets is None or self.scope_facets.storage is None
                        else self.scope_facets.storage.namespace,
                    )
                ),
            )
        if (
            store is None
            and self.scope_facets is not None
            and self.scope_facets.storage is not None
        ):
            state = replace(
                state,
                facets=ScopeFacetsState(
                    storage=StorageScopeState(namespace=self.scope_facets.storage.namespace)
                ),
            )
        return state
