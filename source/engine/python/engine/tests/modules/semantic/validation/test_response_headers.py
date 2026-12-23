"""HTTP response headers (an ETag from an output field, fixed values) and multipart / raw-body routes."""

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

_G = {"$ref": "#/groups/files"}
_OP = "#/operations/files.Fetch"


def _prop(name: str) -> str:
    return f"#/properties/primitives/files.{name}"


def _raw() -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "headers",
        "info": {"title": "Headers", "version": "1"},
        "groups": {"files": {}},
        "features": {"files.Store": {"group": _G}},
        "properties": {
            "primitives": {
                "files.Id": {"group": _G, "type": "string", "kind": "text"},
                "files.Tag": {"group": _G, "type": "string", "kind": "text"},
                "files.Size": {"group": _G, "type": "number", "kind": "integer"},
            }
        },
        "schemas": {
            "files.FileView": {
                "group": _G,
                "fields": {
                    "tag": {"kind": "property", "$ref": _prop("Tag")},
                    "size": {"kind": "property", "$ref": _prop("Size")},
                    "note": {"kind": "property", "$ref": _prop("Tag"), "optional": True},
                },
            }
        },
        "operations": {
            "files.Fetch": {
                "group": _G,
                "feature": {"$ref": "#/features/files.Store"},
                "role": "detail",
                "input": {"fields": [{"name": "id", "value": {"$ref": _prop("Id")}}]},
                "output": {"value": {"$ref": "#/schemas/files.FileView"}},
                "facets": {
                    "http": {
                        "method": "GET",
                        "path": "/files/{id}",
                        "inputs": [
                            {
                                "port": {"$ref": _OP, "direction": "input", "field": "id"},
                                "source": {"kind": "path", "name": "id"},
                            }
                        ],
                        "outputs": [
                            {
                                "port": {"$ref": _OP, "direction": "output"},
                                "response": {
                                    "status": 200,
                                    "headers": [
                                        {"name": "ETag", "field": "tag"},
                                        {"name": "Cache-Control", "value": "private, max-age=60"},
                                    ],
                                },
                            }
                        ],
                    }
                },
            }
        },
    }


def _codes(raw: dict[str, Any]) -> list[str]:
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    return [item.code for item in result.diagnostics if item.severity == "error"]


def _header(raw: dict[str, Any], index: int) -> dict[str, Any]:
    outputs = raw["operations"]["files.Fetch"]["facets"]["http"]["outputs"]
    return cast(dict[str, Any], outputs[0]["response"]["headers"][index])


def test_an_etag_can_come_from_an_output_field_and_a_header_can_be_fixed() -> None:
    assert _codes(_raw()) == []


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda h: h.update({"name": "Content-Type"}), "ir.http.response_header_managed"),
        (lambda h: h.update({"name": "etag"}), "ir.http.response_header_duplicate"),
        (lambda h: h.update({"field": "missing"}), "ir.http.response_header_field_invalid"),
        (lambda h: h.update({"field": "size"}), "ir.http.response_header_field_invalid"),
        (lambda h: h.update({"field": "note"}), "ir.http.response_header_field_invalid"),
    ],
)
def test_a_response_header_is_checked(mutate: Any, code: str) -> None:
    raw = _raw()
    mutate(_header(raw, 1) if code.endswith("duplicate") else _header(raw, 0))
    if code.endswith("duplicate"):
        _header(raw, 1).pop("value", None)
        _header(raw, 1)["value"] = "x"
    assert code in _codes(raw)


def test_a_header_names_exactly_one_of_value_and_field() -> None:
    raw = _raw()
    _header(raw, 0)["value"] = "x"
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
    raw = _raw()
    del _header(raw, 0)["field"]
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)
    raw = _raw()
    _header(raw, 0)["name"] = "Bad Name"
    with pytest.raises(ValidationError):
        DryvIR.model_validate(raw)


_PACK = """\
version: dryv.pack/v1alpha1
key: headers.pack
source: templates
info: {title: Headers, version: "1"}
selections:
  routes:
    subject: operation
    filter:
      all: { facet: http }
    scope: each
templates:
  route: {$ref: '#/selections/routes'}
"""


def test_a_pack_reads_the_response_headers() -> None:
    project = project_from_documents(
        ir=DryvIR.model_validate(_raw()).model_dump_json(by_alias=True, exclude_none=True),
        manifests={"headers": _PACK},
        resources=(
            TextFile(path="packs/headers/templates/{route}/$(subject.name.kebab).txt", content="r"),
        ),
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics
    [artifact] = [item for item in plan.artifacts if item.template_key == "route"]
    paths = sorted(
        (
            "operation.facets.http.outputs[].headers[].name",
            "operation.facets.http.outputs[].headers[].value",
            "operation.facets.http.outputs[].headers[].field",
        )
    )
    context = DemandDrivenContextProjector().project(
        project,
        plan,
        artifact,
        validate_requirements(
            ContextRequirementSet(exact=tuple(ExactContextRequirement(path=p) for p in paths)),
            InvocationEnvelope(subject=cast(Any, "operation"), scope="each"),
        ),
    )
    operation = cast(dict[str, Any], context.root)["operation"]
    headers = operation["facets"]["http"]["outputs"][0]["headers"]
    assert headers == [
        {"name": "ETag", "value": None, "field": "tag"},
        {"name": "Cache-Control", "value": "private, max-age=60", "field": None},
    ]


def _upload() -> dict[str, Any]:
    raw = _raw()
    raw["properties"]["primitives"]["files.Upload"] = {
        "type": "file",
        "group": _G,
        "media_types": ["image/png"],
    }
    op = raw["operations"]["files.Fetch"]
    op["role"] = "action"
    op["facets"]["http"].update({"method": "POST", "path": "/files"})
    op["input"] = {
        "fields": [
            {"name": "caption", "value": {"$ref": _prop("Tag")}},
            {"name": "content", "value": {"$ref": _prop("Upload")}},
        ]
    }
    op["facets"]["http"]["inputs"] = [
        {
            "port": {"$ref": _OP, "direction": "input", "field": "caption"},
            "source": {"kind": "multipart", "name": "caption"},
        },
        {
            "port": {"$ref": _OP, "direction": "input", "field": "content"},
            "source": {
                "kind": "body",
                "representation": {"kind": "bytes", "media_type": "application/octet-stream"},
            },
        },
    ]
    return raw


def test_a_route_cannot_mix_multipart_parts_and_a_raw_bytes_body() -> None:
    raw = _upload()
    assert "ir.http.body_encoding_mixed" in _codes(raw)
    inputs = raw["operations"]["files.Fetch"]["facets"]["http"]["inputs"]
    inputs[1]["source"] = {"kind": "multipart", "name": "content"}
    assert _codes(raw) == []
    inputs[0]["source"] = {"kind": "form", "name": "caption"}
    assert "ir.http.body_encoding_mixed" in _codes(raw)


@pytest.mark.parametrize("name", ["caption", 'bad"name', "bad\\name", "bad\r\nname"])
def test_upload_part_names_are_distinct_and_safe(name: str) -> None:
    raw = _upload()
    inputs = raw["operations"]["files.Fetch"]["facets"]["http"]["inputs"]
    inputs[1]["source"] = {"kind": "multipart", "name": name}
    assert "ir.http.multipart_name_invalid" in _codes(raw)


def test_a_raw_file_has_the_body_to_itself() -> None:
    raw = _upload()
    operation = raw["operations"]["files.Fetch"]
    inputs = operation["facets"]["http"]["inputs"]
    inputs[0]["source"] = inputs[1]["source"]
    assert "ir.http.bytes_body_invalid" in _codes(raw)
    del inputs[0]
    del operation["input"]["fields"][0]
    assert _codes(raw) == []
    operation["input"]["fields"][0]["optional"] = True
    assert "ir.http.bytes_body_invalid" in _codes(raw)
    del operation["input"]["fields"][0]["optional"]
    operation["input"]["fields"][0]["value"]["$ref"] = _prop("Tag")
    assert "ir.http.bytes_body_invalid" in _codes(raw)


def test_multipart_must_bind_file_fields_directly() -> None:
    raw = _upload()
    operation = raw["operations"]["files.Fetch"]
    raw["schemas"]["files.Draft"] = {
        "group": _G,
        "fields": {"file": {"kind": "property", "$ref": _prop("Upload")}},
    }
    operation["input"]["fields"][1]["value"]["$ref"] = "#/schemas/files.Draft"
    operation["facets"]["http"]["inputs"][1]["source"] = {"kind": "multipart", "name": "content"}
    assert "ir.http.multipart_field_invalid" in _codes(raw)


def _fetch(raw: dict[str, Any]) -> dict[str, Any]:
    return cast(dict[str, Any], raw["operations"]["files.Fetch"])


def _tagged() -> dict[str, Any]:
    raw = _raw()
    response = _fetch(raw)["facets"]["http"]["outputs"][0]["response"]
    response["headers"] = [{"name": "Cache-Control", "value": "private"}]
    response["entity_tag"] = "tag"
    return raw


def test_an_entity_tag_reads_a_required_string_output_field() -> None:
    assert _codes(_tagged()) == []


@pytest.mark.parametrize("field", ["missing", "size", "note"])
def test_an_entity_tag_field_is_checked(field: str) -> None:
    raw = _tagged()
    _fetch(raw)["facets"]["http"]["outputs"][0]["response"]["entity_tag"] = field
    assert "ir.http.entity_tag_invalid" in _codes(raw)


def test_an_entity_tag_and_an_etag_header_are_not_both_declared() -> None:
    raw = _tagged()
    _fetch(raw)["facets"]["http"]["outputs"][0]["response"]["headers"].append(
        {"name": "ETag", "field": "tag"}
    )
    assert "ir.http.entity_tag_duplicate" in _codes(raw)


def _conditional() -> dict[str, Any]:
    raw = _raw()
    raw["schemas"]["files.Edit"] = {
        "group": _G,
        "fields": {
            "id": {"kind": "property", "$ref": _prop("Id")},
            "revision": {"kind": "property", "$ref": _prop("Tag"), "optional": True},
        },
    }
    operation = _fetch(raw)
    operation["input"] = {"schema": {"$ref": "#/schemas/files.Edit"}}
    operation["facets"]["http"]["inputs"] = [
        {
            "port": {"$ref": _OP, "direction": "input", "field": "id"},
            "source": {"kind": "path", "name": "id"},
        },
        {
            "port": {"$ref": _OP, "direction": "input", "field": "revision"},
            "source": {"kind": "precondition"},
        },
    ]
    return raw


def test_a_precondition_binds_one_optional_string_field() -> None:
    assert _codes(_conditional()) == []


def test_a_required_or_whole_precondition_is_refused() -> None:
    raw = _conditional()
    raw["schemas"]["files.Edit"]["fields"]["revision"].pop("optional")
    assert "ir.http.precondition_invalid" in _codes(raw)
    raw = _conditional()
    raw["operations"]["files.Fetch"]["facets"]["http"]["inputs"] = [
        {"port": {"$ref": _OP, "direction": "input"}, "source": {"kind": "precondition"}}
    ]
    assert "ir.http.precondition_invalid" in _codes(raw)


def _download() -> dict[str, Any]:
    raw = _raw()
    raw["properties"]["primitives"]["files.Bytes"] = {
        "group": _G,
        "type": "file",
        "media_types": ["application/pdf"],
    }
    raw["schemas"]["files.FileView"]["fields"]["bytes"] = {
        "kind": "property",
        "$ref": _prop("Bytes"),
    }
    response = _fetch(raw)["facets"]["http"]["outputs"][0]["response"]
    response["headers"] = []
    response["representations"] = []
    response["file"] = {"content": "bytes", "file_name": "tag", "content_type": "tag"}
    return raw


def test_a_file_answer_reads_a_file_field_with_its_name_and_type() -> None:
    assert _codes(_download()) == []


@pytest.mark.parametrize(
    "change",
    [
        lambda f: f.update({"content": "tag"}),
        lambda f: f.update({"content": "missing"}),
        lambda f: f.update({"file_name": "size"}),
        lambda f: f.update({"content_type": "note"}),
    ],
)
def test_a_file_answer_is_checked(change: Any) -> None:
    raw = _download()
    change(_fetch(raw)["facets"]["http"]["outputs"][0]["response"]["file"])
    assert "ir.http.file_response_invalid" in _codes(raw)


def test_a_file_answer_sends_no_body() -> None:
    raw = _download()
    _fetch(raw)["facets"]["http"]["outputs"][0]["response"]["representations"] = [{"kind": "json"}]
    assert "ir.http.file_response_invalid" in _codes(raw)


def _answers() -> dict[str, Any]:
    raw = _raw()
    raw["schemas"]["files.Job"] = {
        "group": _G,
        "fields": {"id": {"kind": "property", "$ref": _prop("Id")}},
    }
    raw["properties"]["unions"] = {
        "files.Result": {
            "group": _G,
            "discriminant": "kind",
            "members": {
                "file": {"kind": "reference", "$ref": "#/schemas/files.FileView"},
                "job": {"kind": "reference", "$ref": "#/schemas/files.Job"},
            },
        }
    }
    operation = _fetch(raw)
    operation["output"] = {"value": {"$ref": "#/properties/unions/files.Result"}}
    operation["facets"]["http"]["outputs"] = [
        {
            "port": {"$ref": _OP, "direction": "output"},
            "member": "file",
            "response": {"status": 200},
        },
        {
            "port": {"$ref": _OP, "direction": "output"},
            "member": "job",
            "response": {"status": 202},
        },
    ]
    return raw


def test_an_operation_answers_once_per_union_member() -> None:
    assert _codes(_answers()) == []


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (lambda o: o[1].update({"member": "file"}), "ir.http.answer_member_duplicate"),
        (lambda o: o[1].update({"member": "other"}), "ir.http.answer_member_invalid"),
        (lambda o: o.pop(), "ir.http.answer_member_missing"),
        (lambda o: o[1]["response"].update(status=200), "ir.http.answer_status_duplicate"),
        (lambda o: o[1].pop("member"), "ir.http.answer_member_mixed"),
    ],
)
def test_union_answers_are_checked(change: Any, code: str) -> None:
    raw = _answers()
    change(_fetch(raw)["facets"]["http"]["outputs"])
    assert code in _codes(raw)


def _paged() -> dict[str, Any]:
    raw = _raw()
    raw["schemas"]["files.FileView"]["fields"]["note"]["cursor"] = True
    _fetch(raw)["facets"]["http"]["outputs"][0]["response"]["paging"] = "link-header"
    return raw


def test_a_link_header_page_needs_one_optional_cursor_field() -> None:
    assert "ir.http.paging_invalid" not in _codes(_paged())
    raw = _paged()
    del raw["schemas"]["files.FileView"]["fields"]["note"]["cursor"]
    assert "ir.http.paging_invalid" in _codes(raw)
    raw = _paged()
    raw["schemas"]["files.FileView"]["fields"]["note"].pop("optional")
    assert "ir.http.paging_invalid" in _codes(raw)


def _confirmed() -> dict[str, Any]:
    raw = _raw()
    raw["policies"] = {
        "files.Member": {
            "group": _G,
            "context": {"requires": {"id": {"$ref": _prop("Id")}}},
        }
    }
    operation = _fetch(raw)
    operation["access"] = {"policies": [{"$ref": "#/policies/files.Member"}]}
    operation["facets"]["http"]["inputs"][0]["source"]["confirmed_by"] = {
        "$ref": "#/policies/files.Member"
    }
    return raw


def test_a_path_value_is_confirmed_by_a_policy_the_operation_passes() -> None:
    codes = _codes(_confirmed())
    assert "ir.http.path_confirmation_invalid" not in codes


def test_a_confirming_policy_must_be_passed_and_require_the_field() -> None:
    raw = _confirmed()
    _fetch(raw)["access"] = {}
    assert "ir.http.path_confirmation_invalid" in _codes(raw)
    raw = _confirmed()
    raw["policies"]["files.Member"]["context"]["requires"] = {"other": {"$ref": _prop("Id")}}
    assert "ir.http.path_confirmation_invalid" in _codes(raw)


def test_a_request_field_may_not_share_a_name_with_provided_context() -> None:
    raw = _confirmed()
    raw["policies"]["files.Member"]["context"]["provides"] = {"id": {"$ref": _prop("Id")}}
    assert "ir.http.context_shadowed" in _codes(raw)
