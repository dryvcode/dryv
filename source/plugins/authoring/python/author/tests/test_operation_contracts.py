"""Operation references do not depend on matching input/output contracts."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import OperationState


def test_cache_invalidation_targets_keep_their_distinct_port_shapes() -> None:
    group = dryv.Group("operation_invalidation")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Request")
    class Request(dryv.Schema):
        name = dryv.Field(text)

    update = group.operation("Update", dryv.Operation(input=Request))
    single = group.operation("Single", dryv.Operation(output=text))
    many = group.operation("Many", dryv.Operation(output=Request, array=True))
    update.invalidates(single, many)
    state = next(
        item.state
        for item in dryv.App("invalidation").groups(group).snapshot().declarations
        if item.name == "Update"
    )
    assert isinstance(state, OperationState) and state.execution is not None
    assert len(state.execution.invalidates) == 2
    assert state.effects is None
    with pytest.raises(dryv.AuthoringError, match="registered"):
        update.invalidates(dryv.Operation())
