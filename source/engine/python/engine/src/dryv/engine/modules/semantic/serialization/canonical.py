from __future__ import annotations

import hashlib
import json

from dryv.engine.contracts.semantic import DryvIR


def canonical_ir_json(ir: DryvIR) -> str:
    """Serialize one IR document into deterministic canonical JSON text."""

    boundary_value = ir.model_dump(
        mode="json",
        by_alias=True,
        exclude_none=True,
    )
    if not ir.queries:
        boundary_value.pop("queries", None)
    return json.dumps(
        boundary_value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def semantic_ir_digest(ir: DryvIR) -> str:
    """Return a portable digest derived only from canonical semantic IR."""

    content = canonical_ir_json(ir).encode("utf-8")
    return f"sha256:{hashlib.sha256(content).hexdigest()}"
