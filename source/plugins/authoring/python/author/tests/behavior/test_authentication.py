"""Authentication defaults are explicit authoring sugar for existing operation requirements."""

from __future__ import annotations

from typing import cast

import pytest

from dryv.author import dryv
from dryv.author.access import AppAccess
from dryv.author.app import App
from dryv.author.contracts import AuthorState, OperationState, PolicyEitherState
from dryv.author.group import Group
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.operation import OperationValue as Operation
from dryv.author.project import Project


def authentication(state: AuthorState) -> dict[str, bool]:
    return {
        f"{item.group}.{item.name}": item.state.access.authenticated
        for item in state.declarations
        if isinstance(item.state, OperationState)
    }


def test_app_default_and_operation_exceptions_preserve_false_fallback() -> None:
    group = Group("api")
    feature = group.feature("Users")
    plain = group.operation("Plain", Operation())
    feature.operation("Private", Operation().authenticated())
    feature.operation("Public", Operation().authenticated(False))
    app = App("service").groups(group)
    original = authentication(app.snapshot())
    assert original == {"api.Plain": False, "api.Private": True, "api.Public": False}
    protected = app.authenticated().snapshot()
    assert authentication(protected) == {
        "api.Plain": True,
        "api.Private": True,
        "api.Public": False,
    }
    assert plain.raw.to_state().access.authenticated is False
    assert authentication(app.authenticated(False).snapshot()) == original
    assert authentication(protected)["api.Plain"] is True


def test_nearest_group_override_includes_parent_but_not_parent_app_default() -> None:
    parent = Group("parent").authenticated()
    child = Group("child").parent(parent)
    leaf = Group("leaf").parent(child).authenticated(False)
    for group in (parent, child, leaf):
        group.operation("Read", Operation())
    app = App("service").authenticated(False).groups(parent, child, leaf)
    assert authentication(app.snapshot()) == {
        "parent.Read": True,
        "child.Read": True,
        "leaf.Read": False,
    }
    child.authenticated(False)
    assert authentication(app.snapshot())["child.Read"] is False


def test_shared_operations_conflict_only_when_a_default_is_needed_and_can_recover() -> None:
    group = Group("shared")
    group.operation("Public", Operation().authenticated(False))
    first = App("first").authenticated().groups(group)
    second = App("second").groups(group)
    project = Project("project").apps(first, second)
    assert authentication(project.snapshot()) == {"shared.Public": False}
    group.operation("Inherited", Operation())
    with pytest.raises(AuthoringError, match=r"shared.Inherited.*first.*second"):
        project.snapshot()
    with pytest.raises(AuthoringError, match=r"shared.Inherited"):
        Project("reordered").apps(second, first).snapshot()
    group.authenticated()
    assert authentication(project.snapshot()) == {"shared.Public": False, "shared.Inherited": True}
    assert authentication(second.snapshot())["shared.Inherited"] is True


def test_apps_are_isolated_and_ownership_does_not_depend_on_provision() -> None:
    group = Group("shared")
    operation = group.operation("Read", Operation())
    protected = App("protected").groups(group).authenticated()
    public = App("public").groups(group)
    assert authentication(protected.snapshot()) == {"shared.Read": True}
    assert authentication(public.snapshot()) == {"shared.Read": False}
    assert authentication(protected.snapshot()) == {"shared.Read": True}
    protected.provides(operation)
    assert authentication(protected.snapshot()) == {"shared.Read": True}


def test_consumer_does_not_change_provider_authentication() -> None:
    group = Group("provider")
    operation = group.operation("Read", Operation())
    provider = App("provider").groups(group).provides(operation)
    consumer = App("consumer").authenticated().access(AppAccess(provider, operations=(operation,)))
    project = Project("project").apps(provider, consumer)
    assert authentication(project.snapshot()) == {"provider.Read": False}


def test_explicit_operation_override_wins_over_group_and_shared_apps() -> None:
    group = Group("shared").authenticated(False)
    group.operation("Private", Operation().authenticated())
    group.operation("Public", Operation().authenticated(False))
    project = Project("project").apps(
        App("first").authenticated().groups(group), App("second").groups(group)
    )
    assert authentication(project.snapshot()) == {"shared.Private": True, "shared.Public": False}


def test_does_not_introduce_policy_effect_provision_or_facets() -> None:
    group = Group("api")
    group.operation("Read", Operation())
    state = App("service").authenticated().groups(group).snapshot()
    operation = next(
        item.state for item in state.declarations if isinstance(item.state, OperationState)
    )
    assert operation.access.authenticated
    assert operation.access.policies == ()
    assert operation.effects is None
    assert operation.facets.http is None
    assert state.root_applications[0].state.provides == ()
    assert state.root_applications[0].state.policies == ()


@pytest.mark.parametrize("invalid", [None, 0, 1, "true"])
def test_boolean_values_are_strict(invalid: object) -> None:
    for declaration in (App("service"), Group("api"), Operation()):
        with pytest.raises(AuthoringError, match="boolean"):
            declaration.authenticated(cast(bool, invalid))


def test_domain_imports_and_facade_use_the_same_contracts() -> None:
    assert dryv.App is App
    assert dryv.Group is Group
    assert dryv.Operation is Operation


def test_chained_requirements_preserve_each_policy_and_either_group() -> None:
    group = Group("teams")
    fresh = group.policy("Fresh", custom=True)
    admin = group.policy("Admin", custom=True)
    owner = group.policy("Owner", custom=True)
    active = group.policy("Active", custom=True)
    group.operation(
        "Manage",
        Operation().requires(fresh).requires(dryv.either(admin, owner), active).requires(),
    )
    state = App("service").groups(group).snapshot()
    operation = next(
        item.state for item in state.declarations if isinstance(item.state, OperationState)
    )
    assert operation.access.policies == (
        fresh.ref.ref(),
        PolicyEitherState(either=(admin.ref.ref(), owner.ref.ref())),
        active.ref.ref(),
    )
