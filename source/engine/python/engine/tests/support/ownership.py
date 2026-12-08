"""Shared owner for unit-test declarations that do not exercise group/feature semantics."""

from __future__ import annotations

from dryv.engine.contracts.semantic import Group, GroupRef

TEST_GROUP_NAME = "test"
TEST_GROUP = GroupRef(ref=f"#/groups/{TEST_GROUP_NAME}")


def owner_groups() -> dict[str, Group]:
    return {TEST_GROUP_NAME: Group(description="Test owner")}
