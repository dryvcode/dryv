"""Typed app authoring construction."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, replace
from typing import TYPE_CHECKING, Any, Literal, Protocol, Self, TypeVar, cast

from dryv.author.contracts import (
    ApplicationExecutionState,
    ApplicationState,
    AuthorState,
    DeclRef,
    DurationState,
    EventDelivery,
    HttpCredentialState,
    HttpFailureState,
    RateLimitState,
    RetryState,
    RpcFacetState,
    StoreAccessState,
    StoreReferenceState,
    StoreState,
    TrustedKeyState,
)
from dryv.author.contracts.foundation.metadata import KindChoice
from dryv.author.modules.behavior.behavior import (
    DurationInput,
    UnknownProperties,
    _duration,
    add_rate_limit,
    event_delivery,
    rate_limit_state,
    retry_state,
    scope_rpc,
    unknown_choice,
)
from dryv.author.modules.behavior.handles import Failure, Policy
from dryv.author.modules.behavior.workflows import Workflow
from dryv.author.modules.composition.authentication import AutomaticFailures
from dryv.author.modules.composition.composition import (
    AppDeclaration,
    GroupDeclaration,
)
from dryv.author.modules.composition.facets import AppFacets, HttpScope
from dryv.author.modules.composition.group import Group
from dryv.author.modules.composition.registration import SourceGroup, user_origin
from dryv.author.modules.composition.scope import Scope
from dryv.author.modules.foundation.contexts import Context
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    OperationRef,
    Ref,
    as_decl_ref,
    make_ref,
)
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.interaction.themes import Theme
from dryv.author.modules.interaction.views import Presentation, Surface, View
from dryv.author.modules.persistence.stores import (
    AppScope,
    Store,
    Stores,
    current,
    members,
)

ContextType = TypeVar("ContextType", bound=Context)


if TYPE_CHECKING:
    from dryv.author.modules.interface.facets import Rpc


class ProvidedOperation(Protocol):
    @property
    def ref(self) -> OperationRef | None: ...


@dataclass(frozen=True)
class StoreAccess:
    """What an app may do with one store; no store means the app's default store."""

    store: Store | None = None
    _: KW_ONLY
    read: bool = False
    write: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.store, str):
            raise AuthoringError("Store access requires an authored store reference")
        if not (self.read or self.write):
            raise AuthoringError("Store access must allow read, write or both")


@dataclass(frozen=True)
class AppAccess:
    """The operations of another app this app calls, or forwards behind its own policies."""

    app: App
    _: KW_ONLY
    operations: Sequence[ProvidedOperation]
    relay: bool = False
    policies: Sequence[Policy[Any]] = ()
    approvals: Literal["exact"] | None = None
    expiry: DurationInput | None = None
    streams: bool = False

    def __post_init__(self) -> None:
        if (self.approvals or self.expiry is not None or self.streams) and not self.relay:
            raise AuthoringError("Only a relay takes approvals, expiry or streams")
        if not self.operations:
            raise AuthoringError("App access must list its operations")
        if self.relay and not self.policies:
            raise AuthoringError("A relay requires policies")
        if self.policies and not self.relay:
            raise AuthoringError("Only a relay takes policies")


@dataclass(frozen=True)
class _Relay:
    operations: tuple[ProvidedOperation, ...]
    policies: tuple[Policy[Any], ...]
    approvals: Literal["exact"] | None
    expiry: DurationInput | None
    streams: bool


class App:
    """Strict public app constructor; the private subtype preserves SDK capture recognition."""

    def __new__(cls, name: str) -> Self:
        return cast(Self, object.__new__(_App if cls is App else cls))

    def __init__(self, name: str) -> None:
        # Python invokes the returned _App subtype's initializer.
        raise NotImplementedError

    def _reference(self) -> DeclRef:
        raise NotImplementedError

    @property
    def scope(self) -> Scope:
        """The shared settings of this app: `atlas.scope.timeout(seconds(30))`."""
        return Scope(self)

    def _scope_http(self, value: HttpScope) -> None:
        self.facets(AppFacets(http=value))

    def relays(
        self,
        *operations: ProvidedOperation,
        policies: Sequence[Policy[Any]],
        approvals: Literal["exact"] | None = None,
        expiry: DurationInput | None = None,
        streams: bool = False,
    ) -> Self:
        """Forward only the named operations, each from its unique provider in this project."""
        if (
            not operations
            or not policies
            or any(not isinstance(getattr(op, "ref", None), OperationRef) for op in operations)
        ):
            raise AuthoringError("A relay needs registered operations and policies")
        self._relay_requests.append(_Relay(operations, tuple(policies), approvals, expiry, streams))
        return self

    _relay_requests: list[_Relay]

    def authenticated(self, value: bool = True) -> Self:
        raise NotImplementedError

    def delivery(self, value: EventDelivery) -> Self:
        raise NotImplementedError

    def rpc(self, value: Rpc) -> Self:
        raise NotImplementedError

    def timeout(self, seconds: DurationInput) -> Self:
        raise NotImplementedError

    def retry(
        self,
        *,
        max_attempts: int,
        backoff: DurationInput | None = None,
        growth: Literal["fixed", "exponential"] | None = None,
        ceiling: DurationInput | None = None,
        deadline: Literal["attempt", "call"] | None = None,
    ) -> Self:
        raise NotImplementedError

    def rate_limit(self, *, limit: int, window: DurationInput, key: TrustedKeyState) -> Self:
        raise NotImplementedError

    def unknown_properties(self, policy: UnknownProperties) -> Self:
        raise NotImplementedError

    def automatic_failures(
        self,
        *,
        rate_limited: Failure | None = None,
        unauthenticated: Failure | None = None,
        not_found: Failure | None = None,
    ) -> Self:
        """Name the failures that follow from what an operation is."""
        raise NotImplementedError

    def info(self, *, title: str, version: str = "0.1.0", description: str | None = None) -> Self:
        raise NotImplementedError

    def description(self, value: str) -> Self:
        raise NotImplementedError

    def tags(self, *values: str) -> Self:
        raise NotImplementedError

    def roles(self, *values: str) -> Self:
        raise NotImplementedError

    def notes(self, kind: KindChoice, text: str) -> Self:
        raise NotImplementedError

    def groups(self, *values: Group | type[Group]) -> Self:
        raise NotImplementedError

    def group(self, name: str) -> Group:
        value = Group(name)
        self.groups(value)
        return value

    def stores(
        self, collection: type[Stores], /, *collections: type[Stores], default: Store | None = None
    ) -> Self:
        raise NotImplementedError

    def access(self, *values: StoreAccess | AppAccess) -> Self:
        """List everything this app may touch: stores, and operations of other apps."""
        raise NotImplementedError

    def provides(self, *operations: ProvidedOperation | Group | type[Group]) -> Self:
        """Provide operations one by one, or every operation a group registers.

        A group is read when the app is built, so an operation added to it later is provided too.
        """
        raise NotImplementedError

    def policies(self, *values: Policy[ContextType]) -> Self:
        raise NotImplementedError

    def facets(self, facets: AppFacets) -> Self:
        raise NotImplementedError

    def surfaces(self, *values: Surface) -> Self:
        raise NotImplementedError

    def theme(self, value: Theme) -> Self:
        raise NotImplementedError

    def destination(
        self, name: str, view: View, *, presentation: Presentation | None = None
    ) -> Self:
        raise NotImplementedError

    def transition(
        self,
        name: str,
        source: str,
        target: str,
        *,
        operation: ProvidedOperation | None = None,
        kind: Literal["replace", "overlay"] = "replace",
    ) -> Self:
        raise NotImplementedError

    def execution(self, store: Store | None, *workflows: Workflow) -> Self:
        raise NotImplementedError

    def snapshot(self) -> AuthorState:
        raise NotImplementedError


class _App(AppDeclaration, App):
    authentication_default: bool | None
    timeout_default: DurationState | None
    rpc_default: RpcFacetState | None
    delivery_default: EventDelivery | None
    retry_default: RetryState | None
    rate_limit_defaults: tuple[RateLimitState, ...]
    unknown_default: UnknownProperties | None
    automatic: AutomaticFailures
    http_statuses: tuple[HttpFailureState, ...]
    http_auth: tuple[HttpCredentialState, ...]

    def authenticated(self, value: bool = True) -> Self:
        if not isinstance(value, bool):
            raise AuthoringError("Authentication requires a boolean")
        self.authentication_default = value
        return self

    def timeout(self, seconds: DurationInput) -> Self:
        self.timeout_default = _duration(seconds, "operation timeout")
        return self

    def delivery(self, value: EventDelivery) -> Self:
        """How events this app composes are delivered unless a closer scope says otherwise."""
        self.delivery_default = event_delivery(value)
        return self

    def rpc(self, value: Rpc) -> Self:
        """Offer every operation this app composes over RPC unless it says `rpc=None`."""
        self.rpc_default = scope_rpc(value.raw)
        return self

    def retry(
        self,
        *,
        max_attempts: int,
        backoff: DurationInput | None = None,
        growth: Literal["fixed", "exponential"] | None = None,
        ceiling: DurationInput | None = None,
        deadline: Literal["attempt", "call"] | None = None,
    ) -> Self:
        self.retry_default = retry_state(
            max_attempts, backoff, growth=growth, ceiling=ceiling, deadline=deadline
        )
        return self

    def rate_limit(self, *, limit: int, window: DurationInput, key: TrustedKeyState) -> Self:
        self.rate_limit_defaults = add_rate_limit(
            self.rate_limit_defaults, rate_limit_state(limit, window, key)
        )
        return self

    def unknown_properties(self, policy: UnknownProperties) -> Self:
        self.unknown_default = unknown_choice(policy)
        return self

    def automatic_failures(
        self,
        *,
        rate_limited: Failure | None = None,
        unauthenticated: Failure | None = None,
        not_found: Failure | None = None,
    ) -> Self:
        self.automatic = AutomaticFailures(
            *(
                None
                if value is None
                else as_decl_ref(value.ref, frozenset({"failure"}), "automatic failure")
                for value in (rate_limited, unauthenticated, not_found)
            )
        )
        return self

    def info(self, *, title: str, version: str = "0.1.0", description: str | None = None) -> Self:
        if self._group is not None:
            raise AuthoringError(
                "Document info belongs to capture roots; use application description"
            )
        super().info(title=title, version=version, description=description)
        return self

    def description(self, value: str) -> Self:
        super().description(value)
        return self

    def tags(self, *values: str) -> Self:
        super().tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        super().roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        super().notes(explanation_kind(kind), text)
        return self

    def _reference(self) -> DeclRef:
        return self.ref()

    def group(self, name: str) -> Group:
        return App.group(self, name)

    def groups(self, *values: GroupDeclaration | Group | type[Group]) -> Self:
        super().groups(
            *(
                cast("Any", value).raw if isinstance(value, (Group, type)) else value
                for value in values
            )
        )
        return self

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._origin = user_origin()
        self._info_origin = self._origin
        self.authentication_default = None
        self.timeout_default = None
        self.rpc_default = None
        self.delivery_default = None
        self.retry_default = None
        self.rate_limit_defaults = ()
        self.unknown_default = None
        self.automatic = AutomaticFailures()
        self.http_statuses = ()
        self.http_auth = ()
        self.authored_stores: list[Store] = []
        self.default_store: Store | None = None
        self.pending_access: list[tuple[Store | None, bool, bool]] = []
        self.pending_execution: tuple[Store | None, tuple[Workflow, ...]] | None = None
        self._provided_groups: list[SourceGroup] = []
        self._relay_checks: list[tuple[_App, Ref]] = []
        self._relay_requests = []
        self.http_scope: HttpScope | None = None

    def stores(
        self,
        values: type[Stores] | Mapping[str, StoreState],
        *collections: type[Stores],
        default: Store | None = None,
    ) -> Self:
        # The subclass keeps the SDK boundary signature; consumers see the strict public App contract.
        if isinstance(values, Mapping):
            raise AuthoringError("Author stores with a Stores collection")
        for collection in (values, *collections):
            for declaration in members(collection):
                previous = next(
                    (item for item in self.authored_stores if item.name == declaration.name), None
                )
                if previous is declaration:
                    continue
                if previous is not None:
                    raise AuthoringError(f"Duplicate store: {declaration.name}")
                self.authored_stores.append(declaration)
                self._store_definitions[declaration.name] = declaration.definition
        if default is not None:
            if self.default_store is not None and self.default_store is not default:
                raise AuthoringError("App has conflicting default store declarations")
            self.default_store = default
        return self

    def access(self, *values: StoreAccess | AppAccess) -> Self:
        for value in values:
            if isinstance(value, StoreAccess):
                self.pending_access.append((value.store, value.read, value.write))
            elif isinstance(value, AppAccess):
                self._access_app(value)
            else:
                raise AuthoringError("Access takes StoreAccess or AppAccess values")
        return self

    def _access_app(self, value: AppAccess) -> None:
        provider: object = value.app
        if not isinstance(provider, _App):
            raise AuthoringError("App access requires an authored application")
        refs: list[Ref] = []
        for item in value.operations:
            operation = cast("Ref | ProvidedOperation", item)
            if isinstance(operation, Ref) or operation.ref is None:
                raise AuthoringError("App access requires registered operation handles")
            refs.append(operation.ref)
        if not value.relay:
            self.add_consumed(provider, *refs)
            return
        required: list[Ref] = []
        for wanted in value.policies:
            policy = cast("Ref | Policy[Any]", wanted)
            if isinstance(policy, Ref):
                raise AuthoringError("Relay requires typed policy handles")
            required.append(policy.ref)
        self.add_relay(
            provider,
            *refs,
            policies=required,
            approvals=value.approvals,
            expiry=value.expiry,
            streams=value.streams,
        )
        self._relay_checks.extend((provider, ref) for ref in refs)

    def policies(self, *values: Ref | Policy[ContextType]) -> Self:
        if any(isinstance(item, Ref) for item in values):
            raise AuthoringError("Use typed policy handles")
        super().policies(*(item.ref if isinstance(item, Policy) else item for item in values))
        return self

    def facets(self, facets: AppFacets | None = None, *, http_root: str | None = None) -> Self:
        if facets is None or http_root is not None:
            raise AuthoringError("Use an authored application Facets declaration")
        super().facets(http_root=None if facets.http is None else facets.http.root)
        self.http_scope = facets.http
        self.http_auth = () if facets.http is None else tuple(c.state for c in facets.http.auth)
        self.http_statuses = (
            () if facets.http is None else tuple(item.raw for item in facets.http.statuses)
        )
        return self

    def surfaces(self, *values: Ref | Declaration | Surface) -> Self:
        if not all(isinstance(value, Surface) for value in values):
            raise AuthoringError("Use typed surface declarations")
        super().surfaces(*(value.reference() for value in values if isinstance(value, Surface)))
        return self

    def theme(self, value: Ref | Declaration | Theme) -> Self:
        if not isinstance(value, Theme):
            raise AuthoringError("Use a typed theme declaration")
        super().theme(value.reference())
        return self

    def destination(
        self,
        name: str,
        view: Ref | Declaration | View,
        *,
        presentation: str | Presentation | None = None,
    ) -> Self:
        if not isinstance(view, View) or isinstance(presentation, str):
            raise AuthoringError("Use typed view/presentation declarations")
        if presentation is not None and presentation.view is not view:
            raise AuthoringError("Presentation belongs to another view")
        super().destination(
            name, view.reference(), presentation=None if presentation is None else presentation.name
        )
        return self

    def transition(
        self,
        name: str,
        source: str,
        target: str,
        *,
        operation: Ref | Declaration | ProvidedOperation | None = None,
        kind: Literal["replace", "overlay"] = "replace",
    ) -> Self:
        if isinstance(operation, (Ref, Declaration)):
            raise AuthoringError("Use a typed operation declaration")
        if operation is not None and operation.ref is None:
            raise AuthoringError("Transition operation must be registered")
        super().transition(
            name, source, target, operation=None if operation is None else operation.ref, kind=kind
        )
        return self

    def execution(self, store: str | Store | None, *workflows: Ref | Workflow) -> Self:
        if isinstance(store, str) or any(not isinstance(value, Workflow) for value in workflows):
            raise AuthoringError("Use authored execution store and workflow references")
        self.pending_execution = (
            store,
            tuple(value for value in workflows if isinstance(value, Workflow)),
        )
        return self

    def app_scope(self) -> AppScope:
        return AppScope(
            self.ref(),
            tuple(self.authored_stores),
            self.default_store,
            tuple(group.ref() for group in self._group_map.values()),
        )

    def source_groups(self) -> tuple[SourceGroup, ...]:
        return tuple(group for group in self._group_map.values() if isinstance(group, SourceGroup))

    def to_state(self) -> ApplicationState:
        state = super().to_state()
        if self._relay_requests:
            # Resolve against this project only. Repeated captures never accumulate grants.
            resolved = _App(self._key)
            for request in self._relay_requests:
                for op in request.operations:
                    if op.ref is None:
                        raise AuthoringError("A relay needs a registered operation")
                    providers = [
                        app
                        for app in current().applications
                        if app is not self and op.ref.ref() in app._provided()
                    ]
                    if len(providers) != 1:
                        raise AuthoringError(
                            "A relayed operation needs exactly one other provider in the project"
                        )
                    resolved._access_app(
                        AppAccess(
                            providers[0],
                            operations=(op,),
                            relay=True,
                            policies=request.policies,
                            approvals=request.approvals
                            or (
                                "exact" if getattr(op.ref.declaration, "_approval", None) else None
                            ),
                            expiry=request.expiry,
                            streams=request.streams,
                        )
                    )
            state = replace(state, relays=(*(state.relays or ()), *resolved._relays))
        accesses: list[StoreAccessState] = []
        for selected, can_read, can_write in self.pending_access:
            target = selected if selected is not None else current().app_default(self.ref())
            if target is None:
                raise AuthoringError("App store access requires an unambiguous default")
            if not any(target is item for item in current().apps[self.ref()].stores):
                raise AuthoringError("Access store is not composed in this app")
            accesses.append(
                StoreAccessState(
                    store=StoreReferenceState(ref=f"#/stores/{current().named(target)}"),
                    read=can_read,
                    write=can_write,
                )
            )
        execution = None
        if self.pending_execution is not None:
            selected, workflows = self.pending_execution
            target = selected if selected is not None else current().app_default(self.ref())
            if target is None or not any(
                target is item for item in current().apps[self.ref()].stores
            ):
                raise AuthoringError("Execution needs a composed, unambiguous store")
            execution = ApplicationExecutionState(
                store=StoreReferenceState(ref=f"#/stores/{current().named(target)}"),
                workflows=tuple(value.reference().ref() for value in workflows),
            )
        relays = state.relays or ()
        for provider, ref in self._relay_checks:
            wanted = as_decl_ref(ref, frozenset({"operation"}), "relayed operation")
            if wanted not in provider._provided():
                raise AuthoringError("A relayed operation must be provided by its provider app")
        if len({(item.application, item.operation) for item in relays}) != len(relays):
            raise AuthoringError("An operation is relayed more than once from the same app")
        return replace(
            state, stores=tuple(accesses), execution=execution, provides=self._provided()
        )

    def snapshot(self) -> AuthorState:
        from dryv.author.modules.composition.graph import capture_applications

        return capture_applications(self._key, self._info, self._info_origin, (self,))

    def provides(self, *operations: Ref | ProvidedOperation | Group | type[Group]) -> Self:
        for value in operations:
            if isinstance(value, (Group, type)):
                # Read when the app is built, so operations added afterwards are included.
                self._provided_groups.append(cast("Any", value).raw)
            elif isinstance(value, Ref):
                super().provides(value)
            elif value.ref is None:
                raise AuthoringError("Provided operations must be registered")
            else:
                super().provides(value.ref)
        return self

    def _provided(self) -> tuple[DeclRef, ...]:
        """Every provided operation: the listed ones, then those of provided groups, once each."""
        listed = list(self._provides)
        for group in self._provided_groups:
            listed.extend(
                as_decl_ref(ref, frozenset({"operation"}), "provided operation")
                for ref in _group_operations(group)
            )
        return tuple(dict.fromkeys(listed))


def _group_operations(group: SourceGroup) -> list[Ref]:
    """The concrete operations a group and its features register; a group of events has none."""
    return [
        make_ref(declaration)
        for registry, _, declaration, _ in group.entries()
        if registry == "operations" and not getattr(declaration, "_abstract", False)
    ]


def app(name: str) -> App:
    return App(name)
