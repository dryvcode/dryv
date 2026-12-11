from __future__ import annotations

import pytest

from dryv.engine.contracts.semantic.foundation.naming import (
    qualify,
    split_qualified_name,
    validate_name_part,
)


def test_qualified_name_round_trips_group_and_local_name() -> None:
    assert qualify("users", "User") == "users.User"
    assert split_qualified_name("users.User") == ("users", "User")


def test_group_and_local_names_cannot_contain_qualification_separator() -> None:
    assert validate_name_part("admin.users", kind="group") == "admin.users"
    assert split_qualified_name("admin.users.User") == ("admin.users", "User")
    with pytest.raises(ValueError, match="qualification separator"):
        validate_name_part("User.Profile", kind="local")


def test_qualified_name_requires_exactly_one_separator() -> None:
    for value in ("User", "users..User", ".User", "users."):
        with pytest.raises(ValueError):
            split_qualified_name(value)
