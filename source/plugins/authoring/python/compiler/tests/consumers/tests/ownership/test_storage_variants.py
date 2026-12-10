"""Author-only checks for explicit hooks, constraints and partition layouts."""

from dryv.author.contracts import OperationState, SchemaState

from capability_examples.storagevariants import app


def test_storage_variants_capture_with_explicit_hook_sources_and_no_implicit_effects() -> None:
    snapshot = app.snapshot()
    schemas = {
        item.name: item.state
        for item in snapshot.declarations
        if isinstance(item.state, SchemaState)
    }
    node = schemas["Node"].facets
    assert node is not None and node.storage is not None
    assert [hook.event for hook in node.storage.hooks] == ["insert", "update", "delete"]
    assert [hook.timing for hook in node.storage.hooks] == ["after-commit", "before", "after"]
    assert node.storage.hooks[0].inputs["id"].source == "current"
    assert node.storage.hooks[1].inputs["id"].source == "previous"
    assert node.storage.hooks[2].inputs["change"].source == "change-id"
    constraints = {item.name: item for item in node.storage.constraints or ()}
    assert constraints["ParentRelation"].description == "A parent in the same tenant"
    assert constraints["ParentRelation"].target_fields == ("id", "tenant")
    assert constraints["Reservations"].where is not None
    observe = next(item.state for item in snapshot.declarations if item.name == "Notify")
    assert isinstance(observe, OperationState) and observe.effects is None
    for name, strategy in (("Regional", "list"), ("NumberRange", "range"), ("Daily", "range")):
        facets = schemas[name].facets
        assert facets is not None and facets.storage is not None
        layout = facets.storage.partitioning
        assert layout is not None and layout.strategy == strategy
        if name == "Regional":
            nested = layout.partitions[0].partitioning
            assert nested is not None and nested.strategy == "hash"
        elif name == "Daily":
            assert layout.series is not None and layout.series.unit == "day"
    assert app.snapshot() == snapshot
