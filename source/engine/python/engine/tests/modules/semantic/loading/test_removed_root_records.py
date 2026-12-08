from __future__ import annotations

import json

import pytest

from dryv.engine.modules.semantic.loading import DocumentFormat, DocumentParseError, loads


@pytest.mark.parametrize("kind", ["source", "storage", "exposure", "presentation"])
def test_jsonl_rejects_removed_root_ir_record_kinds(kind: str) -> None:
    records = [
        {"kind": "document", "version": "dryv.ir/v1alpha1", "key": "removed"},
        {"kind": "info", "value": {"title": "Removed", "version": "1"}},
        {"kind": kind, "name": "legacy", "value": {}},
    ]
    content = "".join(f"{json.dumps(record)}\n" for record in records)

    with pytest.raises(DocumentParseError, match="unsupported Runtime IR record kind"):
        loads(content, format=DocumentFormat.JSONL)
