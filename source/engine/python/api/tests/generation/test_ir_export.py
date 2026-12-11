from __future__ import annotations

from io import BytesIO
from zipfile import ZipFile

from dryv.engine.contracts.semantic import DryvIR, Info
from dryv.engine.modules.semantic.serialization import (
    serialize_ir_json,
    serialize_ir_jsonl,
    serialize_ir_yaml,
)

from dryv.api.server.transport.ir import _zip_bytes


def _document() -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="api-export",
        info=Info(title="API Export", version="1"),
    )


def test_ir_zip_is_deterministic_and_contains_real_serialized_files() -> None:
    document = _document()
    first = _zip_bytes(document)
    second = _zip_bytes(document)

    assert first == second
    with ZipFile(BytesIO(first)) as archive:
        assert archive.namelist() == ["dryv.ir.yaml", "dryv.ir.json", "dryv.ir.jsonl"]
        assert archive.read("dryv.ir.yaml").decode() == serialize_ir_yaml(document)
        assert archive.read("dryv.ir.json").decode() == serialize_ir_json(document)
        assert archive.read("dryv.ir.jsonl").decode() == serialize_ir_jsonl(document)
