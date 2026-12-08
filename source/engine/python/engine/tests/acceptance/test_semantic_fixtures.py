from __future__ import annotations

import random
from typing import Literal

import yaml
from pydantic import Field

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.common import ContractModel
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.paths import FIXTURES_ROOT

_FIXTURES = FIXTURES_ROOT / "semantic"


class SemanticFixture(ContractModel):
    id: str = Field(min_length=1)
    file: str = Field(min_length=1)
    classification: Literal["existing", "proposed", "negative", "fixture-only"]
    valid: bool
    diagnostic_codes: list[str] = Field(default_factory=list, alias="diagnosticCodes")
    covers: list[str] = Field(default_factory=list)


class SemanticFixtureCatalog(ContractModel):
    version: Literal["dryv.test-fixtures/v1alpha1"]
    fixtures: list[SemanticFixture]


def _catalog() -> SemanticFixtureCatalog:
    payload: object = yaml.safe_load((_FIXTURES / "catalog.yaml").read_text(encoding="utf-8"))
    return SemanticFixtureCatalog.model_validate(payload)


def _payload(fixture: SemanticFixture) -> object:
    return yaml.safe_load((_FIXTURES / fixture.file).resolve().read_text(encoding="utf-8"))


def _shuffle(value: object, randomizer: random.Random) -> object:
    if isinstance(value, dict):
        items = list(value.items())
        randomizer.shuffle(items)
        return {key: _shuffle(item, randomizer) for key, item in items}
    if isinstance(value, list):
        return [_shuffle(item, randomizer) for item in value]
    return value


def test_semantic_fixture_catalog_is_unique_and_classified() -> None:
    catalog = _catalog()
    ids = tuple(item.id for item in catalog.fixtures)
    assert ids == tuple(sorted(set(ids)))
    assert all(item.covers for item in catalog.fixtures)


def test_semantic_fixtures_match_validation_expectations() -> None:
    for fixture in _catalog().fixtures:
        ir = DryvIR.model_validate(_payload(fixture))
        result = validate_runtime_ir(ir)
        assert result.valid is fixture.valid, fixture.id
        assert {item.code for item in result.diagnostics} == set(fixture.diagnostic_codes)


def test_semantic_fixture_digests_ignore_mapping_insertion_order() -> None:
    for fixture in _catalog().fixtures:
        if not fixture.valid:
            continue
        payload = _payload(fixture)
        original = DryvIR.model_validate(payload)
        shuffled = DryvIR.model_validate(_shuffle(payload, random.Random(20260922)))
        assert semantic_ir_digest(shuffled) == semantic_ir_digest(original), fixture.id
