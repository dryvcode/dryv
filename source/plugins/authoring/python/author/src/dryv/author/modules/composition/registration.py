"""Collect owned declarations and retain origins from user source."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dryv.author.modules.behavior.behavior import UnknownProperties
    from dryv.author.modules.foundation.contexts import Context
    from dryv.author.modules.persistence.stores import GroupFacets, GroupScope
    from dryv.author.modules.schema.fields import FieldInfo, ProjectionSchema, Schema
    from dryv.author.modules.schema.schemas import SchemaDeclaration

from dryv.author.contracts import (
    DeclarationIdentity,
    DurationState,
    EventDelivery,
    GroupState,
    RateLimitState,
    RegistryName,
    RetryState,
    RpcFacetState,
    ScopeFacetsState,
    SourceLocation,
    StorageScopeState,
)
from dryv.author.modules.composition.composition import FeatureDeclaration, GroupDeclaration
from dryv.author.modules.foundation.core import Declaration, Ref


def user_origin() -> SourceLocation | None:
    frame = inspect.currentframe()
    package = Path(__file__).resolve().parents[2]
    try:
        while frame is not None:
            path = Path(frame.f_code.co_filename).resolve()
            if not path.is_relative_to(package):
                return SourceLocation(path=str(path), line=frame.f_lineno)
            frame = frame.f_back
        return None
    finally:
        del frame


@dataclass(frozen=True)
class ExpressionDependencies:
    context: type[Context] | None
    sources: tuple[FieldInfo, ...]
    output: Ref | type[Schema] | ProjectionSchema | None = None


class SourceGroup(GroupDeclaration):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._origin = user_origin()
        self.authentication_default: bool | None = None
        self.timeout_default: DurationState | None = None
        self.rpc_default: RpcFacetState | None = None
        self.delivery_default: EventDelivery | None = None
        self.retry_default: RetryState | None = None
        self.rate_limit_defaults: tuple[RateLimitState, ...] = ()
        self.unknown_default: UnknownProperties | None = None
        self.scope_facets: GroupFacets | None = None
        # The public Group that declares into this one, for shapes a record derives itself.
        self.facade: object | None = None
        self.schemas_by_class: dict[type[Schema], SchemaDeclaration] = {}
        # Registered abstract base classes, so a child class can name its parent.
        self.registered_bases: dict[tuple[str, type], Ref] = {}
        self.origins: dict[DeclarationIdentity, SourceLocation | None] = {}
        self.expression_dependencies: dict[DeclarationIdentity, ExpressionDependencies] = {}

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

    def record_expression(
        self,
        ref: Ref,
        context: type[Context] | None,
        sources: tuple[FieldInfo, ...],
        output: Ref | type[Schema] | ProjectionSchema | None = None,
    ) -> None:
        self.expression_dependencies[ref.ref().identity] = ExpressionDependencies(
            context, sources, output
        )

    def scope(self) -> GroupScope:
        from dryv.author.modules.persistence.stores import GroupScope

        return GroupScope(
            self.ref(),
            None if self._parent is None else self._parent.ref(),
            None
            if self.scope_facets is None or self.scope_facets.storage is None
            else self.scope_facets.storage.store,
        )

    def to_state(self) -> GroupState:
        from dryv.author.modules.persistence.stores import current, reference

        state = super().to_state()
        if state.facets is not None and state.facets.http is not None:
            from dryv.author.modules.composition.facets import local_root

            # The app already supplies the parent part of a derived group address.
            roots = {
                "/" if app.http_scope is None else app.http_scope.root
                for app in current().applications
                if self in app.source_groups()
            }
            if len(roots) == 1:
                root = local_root(next(iter(roots)), state.facets.http.root) or "/"
                state = replace(
                    state, facets=replace(state.facets, http=replace(state.facets.http, root=root))
                )
        store = current().group_default(self.ref())
        # Materialize the selected default using the existing canonical group facet.
        if store is not None:
            state = replace(
                state,
                facets=ScopeFacetsState(
                    http=None if state.facets is None else state.facets.http,
                    storage=StorageScopeState(
                        store=reference(store, self.ref()),
                        namespace=None
                        if self.scope_facets is None or self.scope_facets.storage is None
                        else self.scope_facets.storage.namespace,
                    ),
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
                    http=None if state.facets is None else state.facets.http,
                    storage=StorageScopeState(namespace=self.scope_facets.storage.namespace),
                ),
            )
        return state
