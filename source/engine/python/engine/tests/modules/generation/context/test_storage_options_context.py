"""Index operator classes and full-text options, no-overlap predicates and geography reach a pack."""

from __future__ import annotations

from typing import Any, cast

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.engine import TextFile
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.context.projection import DemandDrivenContextProjector
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.modules.generation.planning.support import project_from_documents

_G = {"$ref": "#/groups/places"}


def _raw() -> dict[str, Any]:
    text = "#/properties/primitives/places.Text"
    flag = "#/properties/primitives/places.Open"
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "storage-options",
        "info": {"title": "Storage options", "version": "1"},
        "groups": {"places": {}},
        "properties": {
            "primitives": {
                "places.Text": {"group": _G, "type": "string", "kind": "text"},
                "places.Open": {"group": _G, "type": "boolean"},
                "places.Window": {"group": _G, "type": "number", "kind": "integer"},
            }
        },
        "expressions": {
            "places.IsOpen": {
                "group": _G,
                "value": {
                    "operator": "equal",
                    "left": {"context": "value", "path": ["open"]},
                    "right": {"value": True},
                },
            }
        },
        "schemas": {
            "places.Place": {
                "group": _G,
                "fields": {
                    "name": {"kind": "property", "$ref": text},
                    "open": {"kind": "property", "$ref": flag},
                    "from": {"kind": "property", "$ref": "#/properties/primitives/places.Window"},
                    "until": {"kind": "property", "$ref": "#/properties/primitives/places.Window"},
                    "area": {
                        "kind": "geometry",
                        "geometry": {"shape": "point", "srid": 4326, "geography": True},
                    },
                },
                "facets": {
                    "storage": {
                        "name": "places",
                        "primary_key": ["name"],
                        "indexes": [
                            {"fields": ["name"], "method": "gin", "text_search": "english"},
                            {"fields": ["name"], "operator_class": "text_pattern_ops"},
                        ],
                        "constraints": [
                            {
                                "name": "OneOpenWindow",
                                "kind": "no-overlap",
                                "start": "from",
                                "end": "until",
                                "where": {"$ref": "#/expressions/places.IsOpen"},
                            }
                        ],
                    }
                },
            }
        },
    }


def test_the_options_are_accepted_by_the_contract_and_validation() -> None:
    ir = DryvIR.model_validate(_raw())
    assert [d for d in validate_runtime_ir(ir).diagnostics if d.severity == "error"] == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda i: i.update({"unique": True}),  # a full-text index cannot be unique
        lambda i: i.update({"fields": ["name", "open"]}),  # one field only
        lambda i: i.update({"method": "btree"}),  # gin or gist
        lambda i: i.update({"operator_class": "gin_trgm_ops"}),  # not together
        lambda i: i.update({"text_search": "English Config"}),  # a plain identifier
    ],
)
def test_a_full_text_index_is_checked_by_the_contract(mutate: Any) -> None:
    raw = _raw()
    mutate(raw["schemas"]["places.Place"]["facets"]["storage"]["indexes"][0])
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


def test_a_where_is_only_for_no_overlap_and_must_read_a_field_of_the_schema() -> None:
    raw = _raw()
    constraint = raw["schemas"]["places.Place"]["facets"]["storage"]["constraints"][0]
    constraint.update({"kind": "acyclic", "field": "name"})
    for key in ("start", "end"):
        del constraint[key]
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
    raw = _raw()
    raw["expressions"]["places.IsOpen"]["value"]["left"]["path"] = ["missing"]
    codes = [d.code for d in validate_runtime_ir(DryvIR.model_validate(raw)).diagnostics]
    assert any("storage_constraint" in code or "expression" in code for code in codes)


_PACK = """\
version: dryv.pack/v1alpha1
key: options.pack
source: templates
info: {title: Options, version: "1"}
selections:
  schemas: {subject: schema, scope: each}
templates:
  schema: {$ref: '#/selections/schemas'}
"""


def test_a_pack_reads_the_options() -> None:
    project = project_from_documents(
        ir=DryvIR.model_validate(_raw()).model_dump_json(by_alias=True, exclude_none=True),
        manifests={"options": _PACK},
        resources=(
            TextFile(
                path="packs/options/templates/{schema}/$(subject.name.kebab).txt", content="s"
            ),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    [artifact] = [item for item in plan.artifacts if item.template_key == "schema"]
    paths = (
        "schema.facets.storage.indexes[].text_search",
        "schema.facets.storage.indexes[].operator_class",
        "schema.facets.storage.constraints[].where.form.kind",
        "schema.fields[].value.geometry.geography",
    )
    requirements = ContextRequirementSet(
        exact=tuple(ExactContextRequirement(path=p) for p in sorted(paths))
    )
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            requirements, InvocationEnvelope(subject=cast(Any, "schema"), scope="each")
        ),
    )
    schema = cast(dict[str, Any], context.root)["schema"]
    indexes = schema["facets"]["storage"]["indexes"]
    assert [(i["text_search"], i["operator_class"]) for i in indexes] == [
        ("english", None),
        (None, "text_pattern_ops"),
    ]
    assert schema["facets"]["storage"]["constraints"][0]["where"]["form"]["kind"] is not None
    geometry = [f for f in schema["fields"] if f["value"]["geometry"] is not None]
    assert geometry[0]["value"]["geometry"]["geography"] is True


def test_a_pack_reads_the_rename_hints() -> None:
    raw = _raw()
    place = raw["schemas"]["places.Place"]
    place["facets"]["storage"]["renamed_from"] = "old_places"
    place["fields"]["name"]["renamed_from"] = "oldTitle"
    project = project_from_documents(
        ir=DryvIR.model_validate(raw).model_dump_json(by_alias=True, exclude_none=True),
        manifests={"options": _PACK},
        resources=(
            TextFile(
                path="packs/options/templates/{schema}/$(subject.name.kebab).txt", content="s"
            ),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    [artifact] = [item for item in plan.artifacts if item.template_key == "schema"]
    paths = ("schema.facets.storage.renamed_from", "schema.fields[].renamed_from.snake")
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(exact=tuple(ExactContextRequirement(path=p) for p in paths)),
            InvocationEnvelope(subject=cast(Any, "schema"), scope="each"),
        ),
    )
    schema = cast(dict[str, Any], context.root)["schema"]
    assert schema["facets"]["storage"]["renamed_from"] == "old_places"
    renamed = [f["renamed_from"] for f in schema["fields"] if f["renamed_from"] is not None]
    assert renamed == [{"snake": "old_title"}]


@pytest.mark.parametrize(
    "field,table",
    [("name", None), (None, "same")],
)
def test_a_rename_cannot_name_something_that_still_exists(
    field: str | None, table: str | None
) -> None:
    raw = _raw()
    place = raw["schemas"]["places.Place"]
    if field is not None:
        place["fields"][field]["renamed_from"] = field
    if table is not None:
        place["facets"]["storage"].update({"name": table, "renamed_from": table})
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
