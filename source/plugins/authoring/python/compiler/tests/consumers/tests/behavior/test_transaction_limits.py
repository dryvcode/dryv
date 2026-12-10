"""Reproduce existing path restrictions without expanding the completion scope."""

import pytest
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.execution import resolve_path

from capability_examples.construction import app


@pytest.mark.parametrize("path", [("scores", "first"), ("pair", "0")])
def test_generic_record_and_tuple_paths_remain_explicitly_unsupported(
    path: tuple[str, ...],
) -> None:
    ir = compile_ir(app.snapshot())
    with pytest.raises(ValueError, match="does not traverse a named object"):
        resolve_path(ir, "#/schemas/construction.Result", list(path))
