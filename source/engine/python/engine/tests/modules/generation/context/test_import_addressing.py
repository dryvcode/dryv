from __future__ import annotations

from pathlib import PurePosixPath

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.usage.build import ImportAddressing
from dryv.engine.modules.generation.context.projection.planning_values import (
    _address,
    _address_directory,
)


def test_project_alias_addresses_files_in_any_destination_beneath_it() -> None:
    alias = ImportAddressing(path="src", prefix="#/")

    assert _address(alias, PurePosixPath("src"), "src/modules/users/user.dto.ts") == (
        "modules/users/user.dto.ts",
        "#/modules/users/user.dto.ts",
    )
    assert _address(alias, PurePosixPath("src"), "src/types/users/role.enum.ts")[1] == (
        "#/types/users/role.enum.ts"
    )


def test_module_style_addresses_use_the_separator_and_strip_extensions() -> None:
    python = ImportAddressing(path="app", prefix="app", separator=".", extension="strip")
    rust = ImportAddressing(path="src", prefix="crate", separator="::", extension="strip")

    assert _address(python, PurePosixPath("app"), "app/users/models.py")[1] == "app.users.models"
    assert _address(rust, PurePosixPath("src"), "src/users/models.rs")[1] == "crate::users::models"


def test_directory_bases_end_with_the_separator() -> None:
    alias = ImportAddressing(path="src", prefix="@gen")

    assert _address_directory(alias, PurePosixPath("src"), "src/modules") == "@gen/modules/"
    assert _address_directory(alias, PurePosixPath("src"), "src") == "@gen"


def test_imports_need_exactly_one_root() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        ImportAddressing(prefix="#/")
    with pytest.raises(ValidationError, match="exactly one"):
        ImportAddressing(root="src", path="src", prefix="#/")
