from __future__ import annotations

import pytest

from dryv.engine.contracts.generation.context.persistence import (
    PersistencePlan,
    SchemaPlan,
    SelectionPlan,
)
from dryv.engine.contracts.generation.context.read_plan import ReadPlanQueryContext
from dryv.engine.contracts.semantic import DryvIR, SchemaField
from dryv.engine.modules.generation.context.projection.behavior_operations import (
    persistence_selections,
)
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    composite_enforces_relation,
    relation_key_pairs,
)
from tests.modules.semantic.validation.test_queries import _ir, _related_ir


def test_typed_plan_preserves_sources_and_execution_and_flattens_deep_selections() -> None:
    ir = _ir()
    operation = ir.operations["reference.List"]
    plan = persistence_plan(ir, "reference.List", operation)
    assert plan.read is not None
    assert plan.read.parameters[0].source.kind == "input"
    assert plan.schemas[0].table == "schemes"
    selection = plan.read.select[0]
    for depth in range(12):
        selection = SelectionPlan(name=f"level{depth}", kind="related", select=[selection])
    plan = plan.model_copy(update={"read": plan.read.model_copy(update={"select": [selection]})})
    projected = persistence_selections(plan)
    assert len(projected.items) == 13


def test_stored_geometry_does_not_block_a_typed_read_plan() -> None:
    ir = _ir()
    schema = ir.schemas["reference.Scheme"]
    geometry = SchemaField.model_validate(
        {"kind": "geometry", "geometry": {"shape": "point", "srid": 4326}}
    )
    ir = ir.model_copy(
        update={
            "schemas": {
                **ir.schemas,
                "reference.Scheme": schema.model_copy(
                    update={"fields": {**schema.fields, "location": geometry}}
                ),
            }
        }
    )
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    field = next(item for item in plan.schemas[0].fields if item.name == "location")
    assert field.scalar == "geometry"
    assert field.geometry is not None and field.geometry.srid == 4326
    assert PersistencePlan.model_validate_json(plan.model_dump_json()) == plan


def test_single_column_constraint_still_covers_its_relation() -> None:
    ir, _ = _related_ir(ordered=True)
    raw = ir.model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["schemas"]["reference.Value"]["facets"]["storage"]["constraints"] = [
        {
            "name": "scheme",
            "kind": "references",
            "fields": ["schemeCode"],
            "target": {"$ref": "#/schemas/reference.Scheme"},
            "target_fields": ["code"],
        }
    ]
    ir = DryvIR.model_validate(raw)
    assert composite_enforces_relation(ir, "reference.Value", "schemeCode")
    assert relation_key_pairs(ir, "reference.Value", "schemeCode") == (("schemeCode", "code"),)


def test_composite_country_relation_survives_query_path_lowering() -> None:
    ir, _ = _related_ir(ordered=True)
    raw = ir.model_dump(mode="json", by_alias=True, exclude_none=True)
    for name in ("reference.Scheme", "reference.Value"):
        raw["schemas"][name]["fields"]["country"] = {
            "kind": "property",
            "$ref": "#/properties/primitives/reference.Code",
        }
    raw["schemas"]["reference.Value"]["facets"]["storage"]["constraints"] = [
        {
            "name": "same_country",
            "kind": "references",
            "fields": ["schemeCode", "country"],
            "target": {"$ref": "#/schemas/reference.Scheme"},
            "target_fields": ["code", "country"],
        }
    ]
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    assert plan.read is not None
    related = next(item for item in plan.read.select if item.kind == "related")
    assert [(pair.source_field, pair.target_field) for pair in related.path[0].matches] == [
        ("country", "country")
    ]


def test_persistence_plan_keeps_the_selected_root_store() -> None:
    ir = _ir()
    raw = ir.model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["stores"] = {"main": {}}
    raw["schemas"]["reference.Scheme"]["facets"]["storage"]["store"] = {"$ref": "#/stores/main"}
    ir = DryvIR.model_validate(raw)
    assert persistence_plan(ir, "reference.List", ir.operations["reference.List"]).store == "main"


def test_a_read_plan_mirrors_into_typed_context() -> None:
    from dryv.engine.modules.generation.context.projection.read_plan import mirror

    ir = _ir()
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    assert plan.read is not None
    context = mirror(plan.read)
    assert isinstance(context, ReadPlanQueryContext)
    assert context.root == plan.read.root
    assert [item.name for item in context.parameters] == [
        item.name for item in plan.read.parameters
    ]
    assert [item.operator for item in context.where] == [item.operator for item in plan.read.where]
    assert context.most == plan.read.most
    assert context.paging in {None, "keyset", "offset", "pages"}


def test_storage_retains_all_pattern_categories() -> None:
    from dryv.engine.modules.generation.persistence.schemas import field_plan

    raw = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["properties"]["primitives"]["reference.Code"]["pattern"] = {
        "match": ["^."],
        "starts": ["a", "b"],
        "ends": ["x", "y"],
        "allow": ["1", "2"],
        "deny": ["3", "4"],
    }
    ir = DryvIR.model_validate(raw)
    field = field_plan(
        ir,
        "code",
        SchemaField.model_validate(
            {"kind": "property", "$ref": "#/properties/primitives/reference.Code"}
        ),
    )
    assert field.patterns == ["^."]
    assert field.starts == ["a", "b"] and field.ends == ["x", "y"]
    assert field.allow == ["1", "2"] and field.deny == ["3", "4"]


@pytest.mark.parametrize("precision", ["second", "millisecond", "microsecond"])
def test_persistence_document_preserves_instant_precision(precision: str) -> None:
    raw = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    group = {"$ref": "#/groups/reference"}
    raw["properties"]["temporal"] = {
        "reference.Moment": {"group": group, "kind": "instant", "precision": precision},
        "reference.Day": {"group": group, "kind": "date"},
    }
    fields = raw["schemas"]["reference.Scheme"]["fields"]
    fields["first"] = {"kind": "property", "$ref": "#/properties/temporal/reference.Moment"}
    fields["day"] = {"kind": "property", "$ref": "#/properties/temporal/reference.Day"}
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    document = plan.schemas[0].model_dump_json(by_alias=True, exclude_none=True)
    stored = {field.name: field for field in SchemaPlan.model_validate_json(document).fields}
    assert stored["first"].scalar == "instant"
    assert stored["first"].precision == precision
    assert stored["day"].scalar == "date" and stored["day"].precision is None
    assert stored["code"].precision is None


def test_temporal_collection_cannot_bypass_scalar_projection() -> None:
    raw = _ir().model_dump(mode="json", by_alias=True, exclude_none=True)
    raw["properties"]["temporal"] = {
        "reference.Moment": {
            "group": {"$ref": "#/groups/reference"},
            "kind": "instant",
            "precision": "microsecond",
        }
    }
    raw["schemas"]["reference.Scheme"]["fields"]["entries"] = {
        "kind": "property",
        "$ref": "#/properties/temporal/reference.Moment",
        "array": {},
    }
    ir = DryvIR.model_validate(raw)
    with pytest.raises(ValueError, match="temporal collection 'entries'"):
        persistence_plan(ir, "reference.List", ir.operations["reference.List"])


def test_inline_plan_round_trips_without_a_named_input() -> None:
    ir = _ir()
    plan = persistence_plan(ir, "reference.List", ir.operations["reference.List"])
    assert plan.input is None
    assert PersistencePlan.model_validate_json(plan.model_dump_json(exclude_none=True)) == plan
