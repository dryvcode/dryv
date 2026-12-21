"""Access values grant only what they name."""

from collections.abc import Callable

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


@pytest.mark.parametrize("word", ["access_store", "consumes", "relays"])
def test_the_replaced_words_are_gone(word: str) -> None:
    assert not hasattr(App("gone"), word)
