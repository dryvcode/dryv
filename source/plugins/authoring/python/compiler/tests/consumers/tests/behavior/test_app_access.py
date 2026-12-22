"""Access values grant only what they name."""

from collections.abc import Callable
from typing import Any, cast

import pytest
from dryv.author import AuthoringError, dryv
from dryv.author.access import AppAccess, StoreAccess
from dryv.author.app import App


def test_store_access_must_allow_something() -> None:
    with pytest.raises(AuthoringError, match="read, write or both"):
        StoreAccess()


def _no_operations() -> AppAccess:
    return AppAccess(App("provider"), operations=())


def _relay_without_policies() -> AppAccess:
    group = dryv.Group("relayed")
    operation = group.operation("Run", dryv.Operation())
    return AppAccess(App("provider"), operations=(operation,), relay=True)


@pytest.mark.parametrize(
    ("build", "message"),
    [(_no_operations, "list its operations"), (_relay_without_policies, "requires policies")],
)
def test_app_access_refuses_incomplete_values(build: Callable[[], AppAccess], message: str) -> None:
    with pytest.raises(AuthoringError, match=message):
        build()


@pytest.mark.parametrize("word", ["access_store", "consumes"])
def test_the_replaced_words_are_gone(word: str) -> None:
    assert not hasattr(App("gone"), word)


def test_relay_shorthand_rejects_the_old_provider_argument_and_resolves_only_listed_operations() -> (
    None
):
    from dryv.compiler.modules.lowering.compile import compile_app

    group = dryv.Group("files")
    run = group.operation("Run", dryv.Operation())
    private = group.operation("Private", dryv.Operation())
    permit = group.policy("Permit", custom=True).role(dryv.PolicyRole.AUTHORIZATION)
    provider = App("daemon").groups(group).provides(run, private)
    api = App("api").groups(group)
    with pytest.raises(AuthoringError, match="registered operations"):
        api.relays(cast(Any, provider), run, policies=(permit,))
    with pytest.raises(AuthoringError, match="policies"):
        api.relays(run, policies=())
    api.relays(run, policies=(permit,))
    with pytest.raises(AuthoringError, match="exactly one"):
        api.snapshot()
    project = dryv.Project("example").apps(api, provider)
    explicit = (
        App("api")
        .groups(group)
        .access(AppAccess(provider, operations=(run,), policies=(permit,), relay=True))
    )
    expected = compile_app(dryv.Project("example").apps(provider, explicit))
    assert compile_app(project) == expected
    assert compile_app(project) == expected
    other = App("other").groups(group).provides(run)
    with pytest.raises(AuthoringError, match="exactly one"):
        dryv.Project("other").apps(other, api, provider).snapshot()
