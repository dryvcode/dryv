from pathlib import Path

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.foundation.refs import StoreRef
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.schemas import effective_storage_store
from dryv.engine.modules.semantic.serialization import serialize_ir_jsonl
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def fixture() -> DryvIR:
    root = Path(__file__).resolve().parents[8]
    ir = loads(
        (root / "source/engine/python/engine/tests/fixtures/ir/coordinated.ir.yaml").read_text(),
        format=DocumentFormat.YAML,
    )
    assert isinstance(ir, DryvIR)
    return ir


def test_named_stores_preserve_soft_targets_and_round_trip_jsonl() -> None:
    ir = fixture()
    result = validate_runtime_ir(ir)
    assert result.valid, result.diagnostics
    assert effective_storage_store(ir, "domain.Order") == "main"
    assert effective_storage_store(ir, "operational.Publication") == "operations"
    assert loads(serialize_ir_jsonl(ir), format=DocumentFormat.JSONL) == ir


def test_cross_store_foreign_keys_and_sql_lifecycle_on_soft_refs_are_rejected() -> None:
    ir = fixture()
    field = ir.schemas["operational.Publication"].fields["customerId"]
    assert field.relation is not None
    ir.schemas["operational.Publication"].fields["customerId"] = field.model_copy(
        update={
            "relation": field.relation.model_copy(
                update={"enforcement": "foreign-key", "resolver": None}
            )
        }
    )
    assert "ir.relation.cross_store_foreign_key" in {
        d.code for d in validate_runtime_ir(ir).diagnostics
    }


def test_schema_override_wins_and_missing_store_is_diagnosed() -> None:
    ir = fixture()
    schema = ir.schemas["domain.Order"]
    assert schema.facets is not None and schema.facets.storage is not None
    ir.schemas["domain.Order"] = schema.model_copy(
        update={
            "facets": schema.facets.model_copy(
                update={
                    "storage": schema.facets.storage.model_copy(
                        update={"store": StoreRef(ref="#/stores/unknown")}
                    )
                }
            )
        }
    )
    assert effective_storage_store(ir, "domain.Order") == "unknown"
    assert "ir.store.missing" in {d.code for d in validate_runtime_ir(ir).diagnostics}
