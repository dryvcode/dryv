"""Composition: groups (registration scopes), features, applications, and the app root."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Literal, Self, TypeVar, cast, overload

from dryv.author._version import AUTHOR_REPRESENTATION_VERSION, AUTHOR_VERSION
from dryv.author.contracts import (
    ApplicationDestinationState,
    ApplicationExecutionState,
    ApplicationState,
    ApplicationTransitionState,
    AuthorState,
    ConsumedOperationState,
    DeclarationIdentity,
    DeclarationKind,
    DeclRef,
    DurationState,
    EventDelivery,
    ExecutionStorageState,
    FeatureState,
    GroupState,
    HttpScopeState,
    InfoState,
    NoteState,
    RateLimitState,
    RegisteredApplication,
    RegisteredDeclaration,
    RegisteredGroup,
    RegistryName,
    RetryState,
    RpcFacetState,
    ScopeFacetsState,
    SourceLocation,
    StorageScopeState,
    StoreAccessState,
    StoreReferenceState,
    StoreState,
)
from dryv.author.contracts.composition.application import ApplicationRelayState
from dryv.author.modules.behavior.behavior import DurationInput, UnknownProperties, _duration
from dryv.author.modules.behavior.failure_profile import FailureProfile
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    OperationRef,
    Ref,
    Refs,
    SchemaRef,
    ViewRef,
    WorkflowRef,
    as_decl_ref,
    caller_origin,
    make_ref,
    require_scoped_key,
    require_text,
)

REGISTRY_KINDS: dict[RegistryName, DeclarationKind] = {
    "primitives": "primitive",
    "enums": "enum",
    "composites": "composite",
    "literals": "literal",
    "unions": "union",
    "records": "record",
    "tuples": "tuple",
    "generics": "generic",
    "temporal": "temporal",
    "schemas": "schema",
    "queries": "query",
    "expressions": "expression",
    "policies": "policy",
    "failures": "failure",
    "events": "event",
    "operations": "operation",
    "views": "view",
    "workflows": "workflow",
    "surfaces": "surface",
    "themes": "theme",
    "features": "feature",
    "applications": "application",
}
PROPERTY_REGISTRIES: dict[DeclarationKind, RegistryName] = {
    kind: registry
    for registry, kind in REGISTRY_KINDS.items()
    if registry
    in {
        "primitives",
        "enums",
        "composites",
        "literals",
        "unions",
        "records",
        "tuples",
        "generics",
        "temporal",
    }
}
FEATURE_OWNED: frozenset[RegistryName] = frozenset(
    {
        "primitives",
        "enums",
        "composites",
        "literals",
        "unions",
        "records",
        "tuples",
        "generics",
        "temporal",
        "schemas",
        "queries",
        "expressions",
        "policies",
        "failures",
        "events",
        "operations",
        "views",
        "workflows",
    }
)

D = TypeVar("D", bound=Declaration)


def _scope_facets(
    http_root: str | None, storage_namespace: str | None = None, storage_store: str | None = None
) -> ScopeFacetsState | None:
    if http_root is None and storage_namespace is None and storage_store is None:
        return None
    if storage_namespace is not None and not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_]*", storage_namespace
    ):
        raise AuthoringError(
            "storage namespace must start with a letter and use letters, digits or _"
        )
    return ScopeFacetsState(
        http=None if http_root is None else HttpScopeState(require_text(http_root, "HTTP root")),
        storage=None
        if storage_namespace is None and storage_store is None
        else StorageScopeState(
            namespace=storage_namespace,
            store=None
            if storage_store is None
            else StoreReferenceState(
                ref=f"#/stores/{require_scoped_key(storage_store, 'store name')}"
            ),
        ),
    )


class _Entry:
    __slots__ = ("declaration", "origin")

    def __init__(self, declaration: Declaration, origin: SourceLocation | None) -> None:
        self.declaration = declaration
        self.origin = origin


class GroupDeclaration(Declaration, MetadataMixin):
    """A semantic domain and the registration scope for its declarations."""

    def __init__(self, name: str) -> None:
        super().__init__("group")
        self._name = ".".join(
            require_scoped_key(part, "group name component") for part in name.split(".")
        )
        self._parent: GroupDeclaration | None = None
        self._base: GroupDeclaration | None = None
        self._abstract = False
        self._description: str | None = None
        self._scope_policies: tuple[DeclRef, ...] = ()
        self._exposures: ScopeFacetsState | None = None
        self._registries: dict[RegistryName, dict[str, _Entry]] = {
            name: {} for name in REGISTRY_KINDS
        }
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        self._origin = caller_origin()

    def group_name(self) -> str:
        return self._name

    def base(self, parent: GroupDeclaration | None, *, abstract: bool) -> None:
        if parent is self:
            raise AuthoringError("a group cannot extend itself")
        self._base = parent
        self._abstract = abstract

    def parent(self, value: GroupDeclaration) -> GroupDeclaration:
        if value is self:
            raise AuthoringError("group cannot be its own parent")
        self._parent = value
        return self

    def description(self, value: str) -> GroupDeclaration:
        self._description = require_text(value, "group description")
        return self

    def facets(
        self,
        *,
        http_root: str | None = None,
        storage_namespace: str | None = None,
        storage_store: str | None = None,
    ) -> GroupDeclaration:
        self._exposures = _scope_facets(http_root, storage_namespace, storage_store)
        return self

    # -- registration --------------------------------------------------------------

    def _register(
        self,
        registry: RegistryName,
        values: Mapping[str, Declaration],
        owner: FeatureDeclaration | None = None,
    ) -> Refs[Ref]:
        expected = REGISTRY_KINDS[registry]
        origin = caller_origin()
        refs: dict[str, Ref] = {}
        for name, declaration in sorted(values.items()):
            if registry in PROPERTY_REGISTRIES.values():
                for component in name.split("."):
                    require_scoped_key(component, f"{registry} registration name component")
            else:
                require_scoped_key(name, f"{registry} registration name")
            if declaration.kind != expected:
                raise AuthoringError(
                    f"invalid {registry} registration for {name}: expected {expected}, "
                    f"received {declaration.kind}"
                )
            if name in self._registries[registry]:
                raise AuthoringError(f"duplicate {self._name}.{registry} registration name: {name}")
            for other_registry, entries in self._registries.items():
                for other_name, entry in entries.items():
                    if entry.declaration is declaration:
                        raise AuthoringError(
                            f"declaration already registered as {self._name}.{other_registry}."
                            f"{other_name}; cannot also register as {registry}.{name}"
                        )
            declaration._register_group(self)
            if owner is not None:
                declaration._register_feature(owner)
            self._registries[registry][name] = _Entry(declaration, origin)
            refs[name] = make_ref(declaration)
        return Refs(refs)

    def properties(
        self, values: Mapping[str, Declaration], _owner: FeatureDeclaration | None = None
    ) -> Refs[Ref]:
        refs: dict[str, Ref] = {}
        for name, declaration in sorted(values.items()):
            registry = PROPERTY_REGISTRIES.get(declaration.kind)
            if registry is None:
                raise AuthoringError(f"{name} is not a property declaration ({declaration.kind})")
            refs.update(self._register(registry, {name: declaration}, _owner))
        return Refs(refs)

    def schemas(self, values: Mapping[str, Declaration]) -> Refs[SchemaRef]:
        return cast(Refs[SchemaRef], self._register("schemas", values))

    def expressions(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("expressions", values)

    @overload
    def policies(self, values: Mapping[str, Declaration], /) -> Refs[Ref]: ...

    @overload
    def policies(self, *values: Ref) -> GroupDeclaration: ...

    def policies(self, *values: Mapping[str, Declaration] | Ref) -> Refs[Ref] | GroupDeclaration:
        """Register policies (``{name: policy()}``) or set scope policies (``*policy_refs``)."""

        if len(values) == 1 and isinstance(values[0], Mapping):
            return self._register("policies", values[0])
        refs: list[DeclRef] = []
        for value in values:
            if isinstance(value, Mapping):
                raise AuthoringError("policy registration takes exactly one mapping")
            refs.append(as_decl_ref(value, frozenset({"policy"}), "scope policy"))
        self._scope_policies = tuple(refs)
        return self

    def failures(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("failures", values)

    def events(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("events", values)

    def queries(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("queries", values)

    def operations(self, values: Mapping[str, Declaration]) -> Refs[OperationRef]:
        return cast(Refs[OperationRef], self._register("operations", values))

    def views(self, values: Mapping[str, Declaration]) -> Refs[ViewRef]:
        return cast(Refs[ViewRef], self._register("views", values))

    def workflows(self, values: Mapping[str, Declaration]) -> Refs[WorkflowRef]:
        return cast(Refs[WorkflowRef], self._register("workflows", values))

    def surfaces(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("surfaces", values)

    def themes(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("themes", values)

    def features(self, values: Mapping[str, FeatureDeclaration]) -> Refs[Ref]:
        return self._register("features", values)

    def feature(self, name: str, *, scope: str | None = None) -> FeatureDeclaration:
        """Register one Feature in this group and return it as a registration scope."""

        declaration = FeatureDeclaration()
        if scope is not None:
            declaration.module_scope = require_text(scope, "module scope")
        self._register("features", {name: declaration})
        return declaration

    def applications(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._register("applications", values)

    def _register_owned(
        self, registry: RegistryName, values: Mapping[str, Declaration], owner: FeatureDeclaration
    ) -> Refs[Ref]:
        if registry not in FEATURE_OWNED:
            raise AuthoringError(f"{registry} cannot be owned by a feature")
        return self._register(registry, values, owner)

    def entries(self) -> list[tuple[RegistryName, str, Declaration, SourceLocation | None]]:
        return [
            (registry, name, entry.declaration, entry.origin)
            for registry, entries in self._registries.items()
            for name, entry in sorted(entries.items())
        ]

    def to_state(self) -> GroupState:
        return GroupState(
            parent=None if self._parent is None else self._parent.ref(),
            extends=None if self._base is None else self._base.ref(),
            abstract=True if self._abstract else None,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            policies=self._scope_policies,
            facets=self._exposures,
        )


if TYPE_CHECKING:
    from dryv.author.modules.composition.facets import HttpScope


class FeatureDeclaration(Declaration, MetadataMixin):
    """A named unit owned by one group; a registration scope for owned declarations."""

    def __init__(self) -> None:
        super().__init__("feature")
        self.module_scope: str | None = None
        self.http_scope: HttpScope | None = None
        self._base: FeatureDeclaration | None = None
        self._abstract = False
        self._failure_profiles: list[FailureProfile] = []
        self._write_failure_profiles: list[FailureProfile] = []
        self.authentication_default: bool | None = None
        self.timeout_default: DurationState | None = None
        self.rpc_default: RpcFacetState | None = None
        self.delivery_default: EventDelivery | None = None
        self.retry_default: RetryState | None = None
        self.rate_limit_defaults: tuple[RateLimitState, ...] = ()
        self.unknown_default: UnknownProperties | None = None
        self._scope_policies: tuple[DeclRef, ...] = ()
        self._description: str | None = None
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def scope_policies(self, *values: Ref) -> Self:
        self._scope_policies = tuple(
            as_decl_ref(v, frozenset({"policy"}), "scope policy") for v in values
        )
        return self

    def failure_defaults(
        self, *profiles: FailureProfile, writes: FailureProfile | None = None
    ) -> Self:
        self._failure_profiles.extend(profiles)
        if writes is not None:
            self._write_failure_profiles.append(writes)
        return self

    def _profiles_for(self, write: bool) -> tuple[FailureProfile, ...]:
        return (*self._failure_profiles, *(self._write_failure_profiles if write else []))

    def description(self, value: str) -> FeatureDeclaration:
        self._description = require_text(value, "feature description")
        return self

    def _owner(self) -> GroupDeclaration:
        if self._group is None:
            raise AuthoringError(
                "Feature must be registered on a Group before it can own declarations"
            )
        return self._group

    def properties(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._owner().properties(values, self)

    def schemas(self, values: Mapping[str, Declaration]) -> Refs[SchemaRef]:
        return cast(Refs[SchemaRef], self._owner()._register_owned("schemas", values, self))

    def expressions(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._owner()._register_owned("expressions", values, self)

    def policies(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._owner()._register_owned("policies", values, self)

    def failures(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._owner()._register_owned("failures", values, self)

    def events(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._owner()._register_owned("events", values, self)

    def queries(self, values: Mapping[str, Declaration]) -> Refs[Ref]:
        return self._owner()._register_owned("queries", values, self)

    def operation(self, name: str, declaration: Declaration) -> OperationRef:
        return self.operations({name: declaration})[name]

    def operations(self, values: Mapping[str, Declaration]) -> Refs[OperationRef]:
        return cast(Refs[OperationRef], self._owner()._register_owned("operations", values, self))

    def views(self, values: Mapping[str, Declaration]) -> Refs[ViewRef]:
        return cast(Refs[ViewRef], self._owner()._register_owned("views", values, self))

    def workflows(self, values: Mapping[str, Declaration]) -> Refs[WorkflowRef]:
        return cast(Refs[WorkflowRef], self._owner()._register_owned("workflows", values, self))

    def base(self, parent: FeatureDeclaration | None, *, abstract: bool) -> None:
        self._base = parent
        self._abstract = abstract

    def to_state(self) -> FeatureState:
        if self._group is None:
            raise AuthoringError("Feature must be registered on a Group")
        return FeatureState(
            module_scope=self.module_scope,
            group=self._group.ref(),
            extends=None if self._base is None else self._base.ref(),
            abstract=True if self._abstract else None,
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
        )


def feature() -> FeatureDeclaration:
    return FeatureDeclaration()


class ApplicationDeclaration(Declaration, MetadataMixin):
    def __init__(self, *, description: str | None = None) -> None:
        super().__init__("application")
        self._description = description
        self._groups: list[GroupDeclaration] = []
        self._execution: ApplicationExecutionState | None = None
        self._store_access: list[StoreAccessState] = []
        self._provides: list[DeclRef] = []
        self._relays: list[ApplicationRelayState] = []
        self._consumes: list[ConsumedOperationState] = []
        self._policies: tuple[DeclRef, ...] = ()
        self._exposures: ScopeFacetsState | None = None
        self._surfaces: tuple[DeclRef, ...] = ()
        self._theme: DeclRef | None = None
        self._destinations: dict[str, ApplicationDestinationState] = {}
        self._transitions: dict[str, ApplicationTransitionState] = {}
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def description(self, value: str) -> Self:
        self._description = require_text(value, "application description")
        return self

    def groups(self, *values: GroupDeclaration) -> Self:
        self._groups = list(values)
        return self

    def add_store_access(self, name: str, *, read: bool = True, write: bool = False) -> Self:
        self._store_access.append(
            StoreAccessState(
                store=StoreReferenceState(ref=f"#/stores/{require_scoped_key(name, 'store name')}"),
                read=read,
                write=write,
            )
        )
        return self

    def provides(self, *operations: Ref) -> Self:
        self._provides.extend(
            as_decl_ref(op, frozenset({"operation"}), "provided operation") for op in operations
        )
        return self

    def add_relay(
        self,
        provider: ApplicationDeclaration,
        *operations: Ref,
        policies: Sequence[Ref],
        approvals: Literal["exact"] | None = None,
        expiry: DurationInput | None = None,
        streams: bool = False,
    ) -> Self:
        if not operations or not policies or provider is self:
            raise AuthoringError("A relay needs another application, operations and policies")
        if approvals not in (None, "exact"):
            raise AuthoringError("relay approvals is 'exact'")
        if expiry is not None and approvals is None:
            raise AuthoringError("relay expiry needs approvals")
        wait = None if expiry is None else _duration(expiry, "relay expiry")
        required = tuple(
            as_decl_ref(item, frozenset({"policy"}), "relay policy") for item in policies
        )
        self._relays.extend(
            ApplicationRelayState(
                application=provider.ref(),
                operation=as_decl_ref(op, frozenset({"operation"}), "relayed operation"),
                policies=required,
                approvals=approvals,
                expiry=wait,
                streams=streams,
            )
            for op in operations
        )
        return self

    def add_consumed(self, provider: ApplicationDeclaration, *operations: Ref) -> Self:
        self._consumes.extend(
            ConsumedOperationState(
                application=provider.ref(),
                operation=as_decl_ref(op, frozenset({"operation"}), "consumed operation"),
            )
            for op in operations
        )
        return self

    def policies(self, *values: Ref) -> Self:
        self._policies = tuple(
            as_decl_ref(v, frozenset({"policy"}), "application policy") for v in values
        )
        return self

    def facets(self, *, http_root: str | None = None) -> Self:
        self._exposures = _scope_facets(http_root)
        return self

    def surfaces(self, *values: Ref | Declaration) -> Self:
        self._surfaces = tuple(
            as_decl_ref(v, frozenset({"surface"}), "application surface") for v in values
        )
        return self

    def theme(self, value: Ref | Declaration) -> Self:
        self._theme = as_decl_ref(value, frozenset({"theme"}), "application theme")
        return self

    def destination(
        self,
        name: str,
        view: Ref | Declaration,
        *,
        presentation: str | None = None,
    ) -> Self:
        key = require_text(name, "destination name")
        if key in self._destinations:
            raise AuthoringError(f"duplicate application destination: {key}")
        self._destinations[key] = ApplicationDestinationState(
            view=as_decl_ref(view, frozenset({"view"}), "destination view"),
            presentation=None
            if presentation is None
            else require_text(presentation, "destination presentation"),
        )
        return self

    def transition(
        self,
        name: str,
        source: str,
        target: str,
        *,
        operation: Ref | Declaration | None = None,
        kind: Literal["replace", "overlay"] = "replace",
    ) -> Self:
        key = require_text(name, "transition name")
        if key in self._transitions:
            raise AuthoringError(f"duplicate application transition: {key}")
        self._transitions[key] = ApplicationTransitionState(
            from_=require_text(source, "transition source"),
            to=require_text(target, "transition target"),
            operation=None
            if operation is None
            else as_decl_ref(operation, frozenset({"operation"}), "transition operation"),
            kind=kind,
        )
        return self

    def execution(self, store: str, *workflows: Ref) -> Self:
        self._execution = ApplicationExecutionState(
            store=StoreReferenceState(ref=f"#/stores/{store}"),
            workflows=tuple(
                as_decl_ref(item, frozenset({"workflow"}), "execution workflow")
                for item in workflows
            ),
        )
        return self

    def to_state(self) -> ApplicationState:
        return ApplicationState(
            stores=tuple(self._store_access),
            execution=self._execution,
            provides=tuple(self._provides),
            consumes=tuple(self._consumes),
            relays=tuple(self._relays) or None,
            group=self._owner_group(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            groups=tuple(
                group.ref() for group in sorted(self._groups, key=lambda g: g.group_name())
            ),
            policies=self._policies,
            facets=self._exposures,
            surfaces=self._surfaces,
            theme=self._theme,
            destinations=dict(sorted(self._destinations.items())),
            transitions=dict(sorted(self._transitions.items())),
        )


def application(*, description: str | None = None) -> ApplicationDeclaration:
    return ApplicationDeclaration(description=description)


class AppDeclaration(ApplicationDeclaration):
    """The root of one authored software blueprint."""

    def __init__(self, name: str, *, description: str | None = None) -> None:
        super().__init__(description=description)
        self._key = require_scoped_key(name, "app name")
        self._info = InfoState(title=self._key, version="0.1.0")
        self._info_origin: SourceLocation | None = caller_origin()
        self._group_map: dict[str, GroupDeclaration] = {}
        self._store_definitions: dict[str, StoreState] = {}

    def info(
        self, *, title: str, version: str = "0.1.0", description: str | None = None
    ) -> AppDeclaration:
        self._info = InfoState(
            title=require_text(title, "info title"),
            version=require_text(version, "info version"),
            description=description,
        )
        self._info_origin = caller_origin()
        return self

    def groups(self, *values: GroupDeclaration) -> AppDeclaration:
        for value in values:
            name = value.group_name()
            if name in self._group_map and self._group_map[name] is not value:
                raise AuthoringError(f"duplicate app group name: {name}")
            self._group_map[name] = value
        super().groups(*self._group_map.values())
        return self

    def stores(self, values: Mapping[str, StoreState]) -> Self:
        for name, definition in values.items():
            require_scoped_key(name, "store name")
            if name in self._store_definitions:
                raise AuthoringError(f"duplicate store: {name}")
            self._store_definitions[name] = definition
        return self

    def snapshot(self) -> AuthorState:
        return _assemble_snapshot(
            self._key,
            self._info,
            self._info_origin,
            self._group_map,
            (
                RegisteredApplication(
                    name=self._key,
                    identity=self.identity,
                    state=self.to_state(),
                    origin=self._origin,
                ),
            ),
            self._store_definitions,
        )


def _assemble_snapshot(
    key: str,
    info: InfoState,
    info_origin: SourceLocation | None,
    group_map: Mapping[str, GroupDeclaration],
    applications: tuple[RegisteredApplication, ...],
    stores: Mapping[str, StoreState],
) -> AuthorState:
    seen: dict[int, str] = {}

    def remember(identity: DeclarationIdentity, location: str) -> None:
        prior = seen.get(id(identity))
        if prior is not None:
            raise AuthoringError(
                f"declaration already composed as {prior}; cannot also compose as {location}"
            )
        seen[id(identity)] = location

    for app in applications:
        remember(app.identity, f"application.{app.name}")
    groups: list[RegisteredGroup] = []
    declarations: list[RegisteredDeclaration] = []
    for name, group in sorted(group_map.items()):
        remember(group.identity, f"groups.{name}")
        groups.append(RegisteredGroup(name, group.identity, group.to_state(), group._origin))
        for registry, local, declaration, origin in group.entries():
            remember(declaration.identity, f"{registry}.{name}.{local}")
            try:
                state = declaration.to_state()
            except Exception as error:
                # Deferred values fail here, after the authored line has returned.
                setattr(error, "dryv_origin", origin)  # noqa: B010
                raise
            if isinstance(state, GroupState):
                raise AuthoringError("Groups compose separately from registered declarations")
            declarations.append(
                RegisteredDeclaration(
                    registry=registry,
                    group=name,
                    name=local,
                    identity=declaration.identity,
                    kind=declaration.kind,
                    state=state,
                    origin=origin,
                )
            )
    return AuthorState(
        representation_version=AUTHOR_REPRESENTATION_VERSION,
        author_version=AUTHOR_VERSION,
        key=key,
        info=info,
        root_applications=applications,
        stores=dict(sorted(stores.items())),
        groups=tuple(groups),
        declarations=tuple(declarations),
        info_origin=info_origin,
    )


class ProjectDeclaration:
    """Explicit compilation root for coordinated applications, not another semantic tier."""

    def __init__(self, name: str) -> None:
        self._key = require_scoped_key(name, "project name")
        self._info = InfoState(title=self._key, version="0.1.0")
        self._apps: dict[str, AppDeclaration] = {}
        self._store_definitions: dict[str, StoreState] = {}

    def info(self, *, title: str, version: str = "0.1.0", description: str | None = None) -> Self:
        self._info = InfoState(
            title=require_text(title, "info title"),
            version=require_text(version, "info version"),
            description=description,
        )
        return self

    def stores(self, values: Mapping[str, StoreState]) -> Self:
        for name, definition in values.items():
            require_scoped_key(name, "store name")
            if name in self._store_definitions:
                raise AuthoringError(f"duplicate store: {name}")
            self._store_definitions[name] = definition
        return self

    def apps(self, *values: AppDeclaration) -> Self:
        for app in values:
            prior = self._apps.get(app._key)
            if prior is not None and prior is not app:
                raise AuthoringError(f"duplicate project application: {app._key}")
            self._apps[app._key] = app
        return self

    def snapshot(self) -> AuthorState:
        if not self._apps:
            raise AuthoringError("project must compose at least one application")
        groups: dict[str, GroupDeclaration] = {}
        applications: list[RegisteredApplication] = []
        stores = dict(self._store_definitions)
        for name, app in sorted(self._apps.items()):
            for store_name, definition in app._store_definitions.items():
                if store_name in stores and stores[store_name] != definition:
                    raise AuthoringError(f"conflicting store: {store_name}")
                stores[store_name] = definition
            applications.append(
                RegisteredApplication(
                    name=name, identity=app.identity, state=app.to_state(), origin=app._origin
                )
            )
            for group_name, group in app._group_map.items():
                prior = groups.get(group_name)
                if prior is not None and prior is not group:
                    raise AuthoringError(
                        f"conflicting group {group_name}: {prior._origin} and {group._origin}"
                    )
                groups[group_name] = group
        return _assemble_snapshot(self._key, self._info, None, groups, tuple(applications), stores)


class _Dryv:
    """Entry points: ``dryv.app(...)`` and ``dryv.group(...)``."""

    @staticmethod
    def project(name: str) -> ProjectDeclaration:
        return ProjectDeclaration(name)

    @staticmethod
    def app(name: str, *, description: str | None = None) -> AppDeclaration:
        return AppDeclaration(name, description=description)

    @staticmethod
    def group(name: str) -> GroupDeclaration:
        return GroupDeclaration(name)


dryv = _Dryv()


def is_dryv_app(value: object) -> bool:
    return isinstance(value, AppDeclaration)


def store(
    *,
    description: str | None = None,
    extensions: Sequence[str] = (),
    namespace_descriptions: Mapping[str, str] | None = None,
    execution_namespace: str | None = None,
) -> StoreState:
    return StoreState(
        execution=None
        if execution_namespace is None
        else ExecutionStorageState(namespace=execution_namespace),
        description=description,
        extensions=tuple(sorted(set(extensions))) or None,
        namespace_descriptions=None
        if namespace_descriptions is None
        else dict(namespace_descriptions),
    )
