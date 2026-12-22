"""Collect a complete authored application graph before resolving snapshot-local defaults."""

from dataclasses import dataclass, replace

from dryv.author.contracts import AuthorState, InfoState, RegisteredApplication, SourceLocation
from dryv.author.modules.composition.app import _App
from dryv.author.modules.composition.authentication import resolve_ownership, resolve_settings
from dryv.author.modules.composition.composition import _assemble_snapshot
from dryv.author.modules.composition.registration import SourceGroup
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.stores import Resolution, Store, resolving
from dryv.author.modules.snapshot.lowering import lower_snapshot


@dataclass(frozen=True)
class ApplicationGraph:
    applications: tuple[_App, ...]
    groups: tuple[SourceGroup, ...]


def collect_applications(roots: tuple[_App, ...]) -> ApplicationGraph:
    if any(root._group is not None for root in roots):
        raise AuthoringError("Group-owned applications must be captured through their owning graph")
    pending = list(roots)
    applications: list[_App] = []
    seen_apps: set[_App] = set()
    groups: dict[str, SourceGroup] = {}
    while pending:
        application = pending.pop()
        if application in seen_apps:
            continue
        seen_apps.add(application)
        applications.append(application)
        for group in application.source_groups():
            name = group.group_name()
            existing = groups.get(name)
            if existing is not None:
                if existing is not group:
                    raise AuthoringError(
                        f"conflicting group {name}: {existing._origin} and {group._origin}"
                    )
                continue
            groups[name] = group
            for registry, _, declaration, _ in group.entries():
                if registry == "applications":
                    if not isinstance(declaration, _App):
                        raise AuthoringError("Group applications require typed App declarations")
                    pending.append(declaration)
    return ApplicationGraph(tuple(applications), tuple(groups[name] for name in sorted(groups)))


def capture_applications(
    key: str,
    info: InfoState,
    origin: SourceLocation | None,
    roots: tuple[_App, ...],
    stores: tuple[Store, ...] = (),
    default: Store | None = None,
) -> AuthorState:
    graph = collect_applications(roots)
    all_stores: dict[str, Store] = {}
    for store in (*stores, *(store for app in graph.applications for store in app.authored_stores)):
        existing = all_stores.get(store.name)
        if existing is not None and existing is not store:
            raise AuthoringError(f"Conflicting store declarations: {store.name}")
        all_stores[store.name] = store
    scopes = tuple(
        replace(
            app.app_scope(),
            stores=tuple(dict.fromkeys((*stores, *app.authored_stores))),
            default=app.default_store or default,
        )
        for app in graph.applications
    )
    with resolving(
        Resolution(scopes, tuple(group.scope() for group in graph.groups), graph.applications)
    ):
        state = _assemble_snapshot(
            key,
            info,
            origin,
            {group.group_name(): group for group in graph.groups},
            tuple(
                RegisteredApplication(
                    name=app._key,
                    identity=app.identity,
                    state=app.to_state(),
                    origin=app._origin,
                )
                for app in sorted(roots, key=lambda value: value._key)
            ),
            {name: declaration.definition for name, declaration in sorted(all_stores.items())},
        )
        state = resolve_settings(state, graph.applications, graph.groups)
        return resolve_ownership(lower_snapshot(state, graph.groups))
