from __future__ import annotations

import importlib

import dryv.author
import pytest


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("operation", "OperationFacets"),
        ("operation", "OperationRole"),
        ("operation.role", "OperationRole"),
        ("projection", "ProjectionPurpose"),
        ("schema", "SchemaFacets"),
        ("http", "HttpScope"),
        ("storage", "Owner"),
        ("storage", "Unique"),
        ("policy", "either"),
        ("policy", "trusted"),
        ("failure", "map_failure"),
    ],
)
def test_a_name_is_public_in_the_module_that_owns_it(module: str, name: str) -> None:
    owner = importlib.import_module(f"dryv.author.{module}")
    assert name in owner.__all__
    assert getattr(owner, name) is getattr(dryv.author, name)
