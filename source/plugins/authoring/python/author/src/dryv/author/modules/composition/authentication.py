"""Resolve app, group and feature settings onto operations without mutating declarations.

Sign-in and rate limits take the closest setting: operation, feature, group and its parents, then
application. Policies accumulate, so a narrower scope cannot drop one.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, TypeVar

from dryv.author.contracts import (
    AssignmentState,
    AuthorState,
    DeclarationIdentity,
    DeclRef,
    DurationState,
    EventDelivery,
    EventState,
    HttpCredentialState,
    HttpFailureState,
    MutationFieldState,
    OperationScopeBindingState,
    OperationScopeState,
    OperationState,
    PolicyEitherState,
    PolicyProvidedValueState,
    QueryRelationState,
    QueryState,
    RateLimitState,
    RegisteredDeclaration,
    RetryState,
    RpcFacetState,
    SchemaFieldRefState,
    SchemaOwnerState,
    SchemaState,
    TransactionFieldState,
    TransactionQueryState,
    TransactionStepState,
    TransactionValueState,
)
from dryv.author.modules.behavior.behavior import OperationDeclaration, UnknownProperties
from dryv.author.modules.behavior.failure_profile import merge_failure_mappings
from dryv.author.modules.composition.facets import local_root
from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import _App
    from dryv.author.modules.composition.registration import SourceGroup

T = TypeVar("T")


@dataclass(frozen=True)
class AutomaticFailures:
    rate_limited: DeclRef | None = None
    unauthenticated: DeclRef | None = None
    not_found: DeclRef | None = None


@dataclass(frozen=True)
class ApplicationDefault:
    name: str
    authenticated: bool
    policies: tuple[DeclRef, ...]
    timeout: DurationState | None
    retry: RetryState | None
    rate_limits: tuple[RateLimitState, ...]
    unknown: UnknownProperties | None
    automatic: AutomaticFailures
    statuses: tuple[HttpFailureState, ...]
    http_auth: tuple[HttpCredentialState, ...]
    groups: frozenset[str]
    rpc: RpcFacetState | None
    delivery: EventDelivery | None


def _lineage(group: SourceGroup, groups: dict[str, SourceGroup]) -> tuple[SourceGroup, ...]:
    """The group followed by its parents."""

    lineage = [group]
    seen = {group.identity}
    while (parent := lineage[-1]._parent) is not None:
        composed = groups.get(parent.group_name())
        if composed is None or composed.identity is not parent.identity:
            raise AuthoringError("Settings default group parent is not composed")
        if composed.identity in seen:
            raise AuthoringError("Group parent cycle in scope settings")
        seen.add(composed.identity)
        lineage.append(composed)
    return tuple(lineage)


def _agreed(candidates: Sequence[tuple[str, T]], setting: str, operation: str) -> T | None:
    """The one value the applications declare, or a diagnostic when they disagree."""

    if any(value != candidates[0][1] for _, value in candidates):
        descriptions = ", ".join(f"{name}={value}" for name, value in candidates)
        raise AuthoringError(
            f"Operation {operation} has conflicting application {setting} defaults "
            f"({descriptions}); set an explicit group or operation requirement"
        )
    return candidates[0][1] if candidates else None


def _credentials(
    operation: str,
    explicit: tuple[HttpCredentialState, ...],
    lineage: Sequence[SourceGroup],
    applications: Sequence[ApplicationDefault],
) -> tuple[HttpCredentialState, ...]:
    """A child can narrow its parent. The outermost choice must satisfy every owning app."""

    accepted = explicit
    outer = explicit
    for group in lineage:
        scope = group.scope_facets
        if not scope or not scope.http or not scope.http.auth:
            continue
        parent = tuple(value.state for value in scope.http.auth)
        if not set(outer) <= set(parent):
            raise AuthoringError(f"operation {operation!r} cannot widen its group credentials")
        accepted = accepted or parent
        outer = parent

    defaults = [(app.name, app.http_auth) for app in applications if app.http_auth]
    if not defaults:
        return accepted
    if accepted:
        for name, allowed in defaults:
            if not set(outer) <= set(allowed):
                raise AuthoringError(
                    f"operation {operation!r} cannot widen application {name!r} credentials"
                )
        return accepted
    _agreed([(name, frozenset(auth)) for name, auth in defaults], "credentials", operation)
    return defaults[0][1]


def _declared(
    applications: Sequence[ApplicationDefault],
    select: Callable[[AutomaticFailures], DeclRef | None],
    operation: str,
) -> DeclRef | None:
    return _agreed(
        [(a.name, value) for a in applications if (value := select(a.automatic)) is not None],
        "automatic failure",
        operation,
    )


def _owner_path(
    root: DeclRef, schemas: dict[DeclarationIdentity, SchemaState]
) -> tuple[tuple[QueryRelationState, ...], DeclRef, tuple[SchemaOwnerState, ...]] | None:
    """Follow owner relations from a schema to the fields policy values fill."""

    through: list[QueryRelationState] = []
    seen: set[DeclarationIdentity] = set()
    current: DeclRef | None = root
    while current is not None and current.identity not in seen:
        seen.add(current.identity)
        declaring: DeclRef | None = current
        inherited: set[DeclarationIdentity] = set()
        schema = None
        while declaring is not None and declaring.identity not in inherited:
            inherited.add(declaring.identity)
            schema = schemas.get(declaring.identity)
            if schema is None or schema.owner:
                break
            declaring = schema.extends
        if schema is None or not schema.owner:
            return None
        if all(owner.policy is not None for owner in schema.owner):
            return tuple(through), current, schema.owner
        owner = schema.owner[0]
        field = schema.fields.get(owner.field)
        if field is None or field.relation is None:
            return None
        through.append(QueryRelationState(SchemaFieldRefState(current, owner.field), "forward"))
        current = field.relation.target.schema
    return None


def _apply_ownership(
    operation: OperationState,
    schemas: dict[DeclarationIdentity, SchemaState],
    queries: dict[DeclarationIdentity, QueryState],
) -> OperationState:
    """Write a declared owner onto an operation on that schema, unless it crosses owners."""

    root = None
    if operation.mutation is not None:
        root = operation.mutation.target
    elif operation.query is not None:
        query = queries.get(operation.query.query.identity)
        root = None if query is None else query.root
    if root is None or any(item.identity == root.identity for item in operation.across or ()):
        return operation
    path = _owner_path(root, schemas)
    if path is None:
        return operation
    through, holder, owners = path
    values = [(o.field, o.policy, o.name) for o in owners if o.policy and o.name]

    mutation = operation.mutation
    creates = mutation is not None and mutation.kind == "create" and not through
    operation = _require_owner(operation, values, creates)
    if creates and mutation is not None:
        # With two owners the author writes which one a create fills. An authored assignment
        # to a single owner stays too; the Engine rejects a wrong one.
        field, policy, value_name = values[0]
        if len(values) > 1 or any(item.field.field == field for item in mutation.assignments):
            return operation
        value = AssignmentState(kind="policy", policy=policy, name=value_name)
        target = SchemaFieldRefState(schema=holder, field=field)
        return replace(
            operation,
            mutation=replace(
                mutation,
                assignments=(*mutation.assignments, MutationFieldState(target, value)),
            ),
        )
    bindings = () if operation.scope is None else operation.scope.bindings
    fields = {field for field, _, _ in values}
    if any(item.target.field in fields for item in bindings):
        return operation
    owned = _owned_bindings(holder, through, values)
    return replace(operation, scope=OperationScopeState(bindings=(*bindings, *owned)))


def _apply_step_ownership(
    steps: tuple[TransactionStepState, ...],
    operation: OperationState,
    schemas: dict[DeclarationIdentity, SchemaState],
) -> tuple[tuple[TransactionStepState, ...], OperationState]:
    """Give every data step the scope and owner an ordinary operation on its record gets."""

    found: list[TransactionStepState] = []
    for step in steps:
        inner, operation = _apply_step_ownership(step.steps, operation, schemas)
        otherwise, operation = _apply_step_ownership(step.otherwise, operation, schemas)
        step = replace(step, steps=inner, otherwise=otherwise)
        root = step.target
        crossed = root is not None and any(
            item.identity == root.identity for item in operation.across or ()
        )
        path = None if root is None or crossed else _owner_path(root, schemas)
        if path is None:
            found.append(step)
            continue
        through, holder, owners = path
        values = [(o.field, o.policy, o.name) for o in owners if o.policy and o.name]
        creates = step.kind == "create" and not through
        operation = _require_owner(operation, values, creates)
        if creates:
            field, policy, value_name = values[0]
            if len(values) == 1 and all(item.field != field for item in step.set):
                value = TransactionValueState(kind="policy", policy=policy, name=value_name)
                step = replace(step, set=(*step.set, TransactionFieldState(field, value)))
        else:
            step = replace(
                step,
                scope=OperationScopeState(bindings=_owned_bindings(holder, through, values)),
            )
        found.append(step)
    return tuple(found), operation


def _owned_live(event: EventState, schemas: dict[DeclarationIdentity, SchemaState]) -> EventState:
    """Scope a live event by its payload's owner, unless it says otherwise."""

    live = event.live
    assert live is not None
    if live.across or live.scope is not None:
        return event
    path = None if event.payload is None else _owner_path(event.payload, schemas)
    if path is None or path[0]:
        raise AuthoringError(
            "A live event without an owned payload says who sees it: add live_scope(...) "
            "or across=True"
        )
    through, holder, owners = path
    values = [(o.field, o.policy, o.name) for o in owners if o.policy and o.name]
    wanted = tuple(dict.fromkeys(policy for _, policy, _ in values))
    missing = tuple(policy for policy in wanted if policy not in live.policies)
    added: tuple[DeclRef | PolicyEitherState, ...] = missing
    if len(wanted) > 1:
        added = (PolicyEitherState(either=wanted),) if missing else ()
    scope = OperationScopeState(bindings=_owned_bindings(holder, through, values))
    return replace(event, live=replace(live, policies=(*live.policies, *added), scope=scope))


def _require_owner(
    operation: OperationState, values: list[tuple[str, DeclRef, str]], creates: bool
) -> OperationState:
    # A record has one of two owners, so passing either policy is enough. A create names the
    # owner it fills, and the author requires that policy.
    wanted = tuple(dict.fromkeys(policy for _, policy, _ in values))
    missing = tuple(policy for policy in wanted if policy not in operation.access.policies)
    added: tuple[DeclRef | PolicyEitherState, ...] = missing
    if len(wanted) > 1:
        added = () if creates or not missing else (PolicyEitherState(either=wanted),)
    if not added or any(
        isinstance(item, PolicyEitherState) and item in added for item in operation.access.policies
    ):
        return operation
    return replace(
        operation,
        access=replace(operation.access, policies=(*operation.access.policies, *added)),
    )


def _owned_bindings(
    holder: DeclRef,
    through: tuple[QueryRelationState, ...],
    values: list[tuple[str, DeclRef, str]],
) -> tuple[OperationScopeBindingState, ...]:
    return tuple(
        OperationScopeBindingState(
            target=SchemaFieldRefState(schema=holder, field=field),
            source=PolicyProvidedValueState(policy=policy, name=value_name),
            through=through or None,
            any_of=True if len(values) > 1 else None,
        )
        for field, policy, value_name in values
    )


def _limits(*tiers: tuple[RateLimitState, ...]) -> tuple[RateLimitState, ...]:
    """Every limit applies; for one key and window the closest tier's count is used."""

    found: list[RateLimitState] = []
    taken: set[tuple[object, object]] = set()
    for tier in tiers:
        added = [item for item in tier if (item.key, item.window) not in taken]
        found.extend(added)
        taken.update((item.key, item.window) for item in added)
    return tuple(found)


def resolve_settings(
    state: AuthorState, applications: tuple[_App, ...], groups: tuple[SourceGroup, ...]
) -> AuthorState:
    scopes = sorted(
        (
            ApplicationDefault(
                app._key,
                False if app.authentication_default is None else app.authentication_default,
                app._policies,
                app.timeout_default,
                app.retry_default,
                app.rate_limit_defaults,
                app.unknown_default,
                app.automatic,
                app.http_statuses,
                app.http_auth,
                frozenset(group.group_name() for group in app.source_groups()),
                app.rpc_default,
                app.delivery_default,
            )
            for app in applications
        ),
        key=lambda scope: scope.name,
    )
    groups_by_name = {group.group_name(): group for group in groups}
    operations = {
        declaration.identity: declaration
        for group in groups
        for registry, _, declaration, _ in group.entries()
        if registry == "operations" and isinstance(declaration, OperationDeclaration)
    }
    single_queries = {
        item.identity
        for item in state.declarations
        if isinstance(item.state, QueryState) and item.state.cardinality != "many"
    }
    names = {item.identity: f"{item.group}.{item.name}" for item in state.declarations}
    resolved: dict[DeclarationIdentity, OperationState] = {}
    for item in state.declarations:
        if not isinstance(item.state, OperationState):
            continue
        operation = operations[item.identity]
        name = f"{item.group}.{item.name}"
        feature = operation._feature
        lineage = _lineage(groups_by_name[item.group], groups_by_name)
        # Closest first.
        narrower = (*(() if feature is None else (feature,)), *lineage)
        composed = [scope for scope in scopes if item.group in scope.groups]

        requirement = operation._authenticated
        # A base that states it is closer than the group's and feature's default.
        base = operation._parent
        while requirement is None and base is not None:
            parent = operations.get(base.identity)
            if parent is None:
                break
            requirement = parent._authenticated
            base = parent._parent
        for scope in narrower:
            if requirement is None:
                requirement = scope.authentication_default
        if requirement is None:
            requirement = bool(
                _agreed(
                    [(scope.name, scope.authenticated) for scope in composed],
                    "authentication",
                    name,
                )
            )

        timeout = item.state.execution.timeout
        retry = item.state.execution.retry
        for scope in narrower:
            if timeout is None:
                timeout = scope.timeout_default
            if retry is None:
                retry = scope.retry_default
        if timeout is None:
            timeout = _agreed(
                [(s.name, s.timeout) for s in composed if s.timeout is not None], "timeout", name
            )
        if retry is None:
            retry = _agreed(
                [(s.name, s.retry) for s in composed if s.retry is not None], "retry", name
            )
        shared_limits = _agreed(
            [(s.name, s.rate_limits) for s in composed if s.rate_limits], "rate limit", name
        )
        limits = _limits(
            item.state.execution.rate_limits,
            *(scope.rate_limit_defaults for scope in narrower),
            shared_limits or (),
        )

        unknown = item.state.unknown_properties
        for scope in narrower:
            if unknown is None:
                unknown = scope.unknown_default
        if unknown is None:
            unknown = _agreed(
                [(s.name, s.unknown) for s in composed if s.unknown is not None],
                "unknown properties",
                name,
            )

        # An application that declares no policies adds none and does not conflict.
        shared = _agreed(
            [(s.name, frozenset(s.policies)) for s in composed if s.policies], "policy", name
        )
        policies: list[DeclRef | PolicyEitherState] = [
            *(next(s.policies for s in composed if s.policies) if shared else ()),
            *(ref for scope in reversed(narrower) for ref in scope._scope_policies),
            *item.state.access.policies,
        ]

        if operation.owned_provider is not None:
            provider = operation.owned_provider
            base = operation._parent
            guaranteed = provider in policies
            while not guaranteed and base is not None and base.identity in operations:
                inherited = operations[base.identity]
                guaranteed = provider in inherited._policies
                base = inherited._parent
            if not guaranteed or item.state.across:
                raise AuthoringError(
                    f"{name}.owned() requires the owner's guaranteed policy and scope"
                )
        query, mutation = item.state.query, item.state.mutation
        if query is not None and query.missing is None and query.query.identity in single_queries:
            query = replace(query, missing=_declared(composed, lambda value: value.not_found, name))
        if mutation is not None and mutation.missing is None and mutation.kind != "create":
            mutation = replace(
                mutation, missing=_declared(composed, lambda value: value.not_found, name)
            )
        automatic = (
            None if not limits else _declared(composed, lambda value: value.rate_limited, name),
            _declared(composed, lambda value: value.unauthenticated, name) if requirement else None,
            None if query is None else query.missing,
            None if mutation is None else mutation.missing,
        )
        failures = tuple(
            dict.fromkeys((*item.state.failures, *(ref for ref in automatic if ref is not None)))
        )

        facets = item.state.facets
        if facets.rpc is None and not operation.rpc_excluded:
            offered = next(
                (scope.rpc_default for scope in narrower if scope.rpc_default is not None),
                None,
            ) or _agreed([(s.name, s.rpc) for s in composed if s.rpc is not None], "rpc", name)
            if offered is not None:
                facets = replace(facets, rpc=offered)
        http_facet = facets.http
        if http_facet is not None:
            app_scopes = [
                (app._key, app.http_scope)
                for app in applications
                if app.http_scope is not None and groups_by_name[item.group] in app.source_groups()
            ]
            # Independent app roots, credentials and status mappings stay on their owners.
            defaults = _agreed(
                [
                    (key, replace(setting, root="/", auth=(), statuses=()))
                    for key, setting in app_scopes
                ],
                "HTTP defaults",
                name,
            )
            roots = {setting.root for _, setting in app_scopes}
            app_root = next(iter(roots)) if len(roots) == 1 else "/"
            effective = None if defaults is None else replace(defaults, root=app_root)
            for ancestor in reversed(lineage):
                settings = ancestor.scope_facets
                if settings is not None and settings.http is not None:
                    effective = settings.http.under(effective)
            base_root = "/" if effective is None else effective.root
            for child in (
                None if feature is None else feature.http_scope,
                operation.http_route_scope,
            ):
                if child is not None:
                    effective = child.under(effective)
            if operation.http_render is not None:
                route = operation.http_render(effective)
                prefix = "" if effective is None else local_root(base_root, effective.root)
                http_facet = replace(
                    route,
                    path=prefix + route.path if route.path != "/" else prefix or "/",
                    failures=http_facet.failures,
                )
                facets = replace(facets, http=http_facet)
            if effective is not None and effective.auth:
                allowed = tuple(credential.state for credential in effective.auth)
                if not set(http_facet.auth or ()) <= set(allowed):
                    raise AuthoringError(f"Operation {name} cannot widen its scope credentials")
                if not http_facet.auth:
                    http_facet = replace(http_facet, auth=allowed)
                    facets = replace(facets, http=http_facet)
            accepted = _credentials(name, http_facet.auth or (), lineage, composed)
            if accepted and not http_facet.auth:
                http_facet = replace(http_facet, auth=accepted)
                facets = replace(facets, http=http_facet)
            profiles = (
                *(() if feature is None else feature._profiles_for(mutation is not None)),
                *operation._failure_profiles,
            )
            for mapping in http_facet.failures:
                if mapping.failure not in failures:
                    raise AuthoringError(
                        f"Operation {name} maps a failure it does not declare; "
                        "declare it with failures(...) or remove the HTTP status"
                    )
            mappings = {mapping.failure: mapping for mapping in http_facet.failures}
            for failure in failures:
                if failure in mappings:
                    continue
                found = merge_failure_mappings(
                    [m for p in profiles for m in p.http_mappings if m.failure == failure],
                    (),
                    lambda mapping: mapping.failure,
                )
                if not found and effective is not None:
                    found = tuple(
                        status.raw for status in effective.statuses if status.raw.failure == failure
                    )
                status = (
                    found[0]
                    if found
                    else _agreed(
                        [(s.name, m) for s in composed for m in s.statuses if m.failure == failure],
                        "failure status",
                        name,
                    )
                )
                if status is not None:
                    mappings[failure] = status
                elif failure in automatic:
                    raise AuthoringError(
                        f"Operation {name} is reachable over HTTP and fails automatically with "
                        f"{names[failure.identity]}, but no scope gives that failure a status"
                    )
            if effective is not None and effective.errors is not None:
                for failure, mapping in mappings.items():
                    if mapping.representation is None:
                        mappings[failure] = replace(mapping, representation=effective.errors._state)
            facets = replace(facets, http=replace(http_facet, failures=tuple(mappings.values())))
        settled = replace(
            item.state,
            failures=failures,
            unknown_properties=unknown,
            query=query,
            mutation=mutation,
            facets=facets,
            access=replace(
                item.state.access,
                authenticated=requirement,
                policies=tuple(dict.fromkeys(policies)),
            ),
            execution=replace(
                item.state.execution, rate_limits=limits, timeout=timeout, retry=retry
            ),
        )
        resolved[item.identity] = settled
    return replace(
        state,
        declarations=tuple(
            replace(item, state=resolved[item.identity])
            if item.identity in resolved
            else _delivered(item, groups_by_name, scopes)
            for item in state.declarations
        ),
    )


def _delivered(
    item: RegisteredDeclaration,
    groups: dict[str, SourceGroup],
    scopes: list[ApplicationDefault],
) -> RegisteredDeclaration:
    """Settle an event's delivery from the closest scope that states one; there is no default."""

    if not isinstance(item.state, EventState) or item.state.delivery is not None:
        return item
    group = groups[item.group]
    declaration = next(
        value
        for registry, _, value, _ in group.entries()
        if registry == "events" and value.identity == item.identity
    )
    name = f"{item.group}.{item.name}"
    feature = declaration._feature
    delivery = next(
        (
            scope.delivery_default
            for scope in (*(() if feature is None else (feature,)), *_lineage(group, groups))
            if scope.delivery_default is not None
        ),
        None,
    ) or _agreed(
        [
            (scope.name, scope.delivery)
            for scope in scopes
            if item.group in scope.groups and scope.delivery is not None
        ],
        "delivery",
        name,
    )
    if delivery is None:
        raise AuthoringError(
            f"Event {name} states no delivery; set it on the event or a scope to GUARANTEED or BEST"
        )
    return replace(item, state=replace(item.state, delivery=delivery))


def resolve_ownership(state: AuthorState) -> AuthorState:
    """Apply declared schema owners; runs after class schemas have their facets."""

    schemas = {
        item.identity: item.state
        for item in state.declarations
        if isinstance(item.state, SchemaState)
    }
    queries = {
        item.identity: item.state
        for item in state.declarations
        if isinstance(item.state, QueryState)
    }
    transactions = {
        item.identity: item.state
        for item in state.declarations
        if isinstance(item.state, TransactionQueryState)
    }
    scoped: dict[DeclarationIdentity, TransactionQueryState] = {}
    declarations = []
    for item in state.declarations:
        operation = item.state
        if isinstance(operation, EventState) and operation.live is not None:
            declarations.append(replace(item, state=_owned_live(operation, schemas)))
            continue
        if not isinstance(operation, OperationState):
            declarations.append(item)
            continue
        query = None if operation.query is None else operation.query.query.identity
        transaction = None if query is None else transactions.get(query)
        if query is None or transaction is None:
            operation = _apply_ownership(operation, schemas, queries)
        else:
            steps, operation = _apply_step_ownership(transaction.steps, operation, schemas)
            applied = replace(transaction, steps=steps)
            if scoped.setdefault(query, applied) != applied:
                raise AuthoringError("Operations sharing a transaction must cross the same owners")
        declarations.append(replace(item, state=operation))
    return replace(
        state,
        declarations=tuple(
            replace(item, state=scoped[item.identity]) if item.identity in scoped else item
            for item in declarations
        ),
    )
