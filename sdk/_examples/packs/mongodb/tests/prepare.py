"""Generate MongoDB proof plans from the same canonical execution fixture as PostgreSQL."""

import json
import shutil
from pathlib import Path

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.loading import load
from dryv.engine.modules.semantic.validation import validate_runtime_ir

root = Path(__file__).resolve().parents[5]
ir = load(root / "sdk/_examples/packs/nestjs-execution/tests/fixture/dryv.ir.yaml")
assert isinstance(ir, DryvIR)
# Deployment variants keep the same domain bodies; only explicit isolation requirements differ.
for name, query in ir.queries.items():
    if isinstance(query, TransactionQuery):
        ir.queries[name] = query.model_copy(update={"isolation": "snapshot"})
validation = validate_runtime_ir(ir)
if not validation.valid:
    raise ValueError("; ".join(item.message for item in validation.diagnostics))
plans = {
    name: persistence_plan(ir, name, ir.operations[name]).model_dump(
        mode="json", by_alias=True, exclude_none=True
    )
    for name in [
        "AtomicQuiet",
        "AtomicRollback",
        "AtomicNested",
        "AtomicSavepoint",
        "ReadItem",
        "ItemTree",
    ]
}
output = Path(__file__).with_name(".dryv")
output.mkdir(exist_ok=True)
(output / "plans.ts").write_text(
    'import type { Plan } from "#runtime/persistence.types";\nexport const plans = '
    + json.dumps(plans)
    + " satisfies { [name: string]: Plan };\n"
)

shutil.copytree(
    Path(__file__).parent.parent / "templates/{runtime}",
    output / "runtime",
    dirs_exist_ok=True,
)
