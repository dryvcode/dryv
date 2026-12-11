from __future__ import annotations

from dataclasses import replace

import pytest
from dryv.author.modules.behavior.behavior import http as http
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import query as query_param
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import projection as projection
from dryv.author.modules.schema.schemas import schema as schema

from dryv.compiler.modules.lowering import AuthoringValidationError, compile_ir
from support.compilation import _cart_app


def test_rejects_query_operator_unsupported_by_target() -> None:
    core = dryv.group("core")
    values = core.properties({"Flag": prop.boolean()})
    core.schemas({"Item": schema({"flag": field(values.Flag).query(filter=["starts_with"])})})

    with pytest.raises(AuthoringValidationError, match="starts-with"):
        compile_ir(dryv.app("test").groups(core).snapshot())


def test_projection_requires_an_explicit_purpose() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    core.schemas({"UserShape": schema().projection(projection(models.User))})

    with pytest.raises(ValueError, match="projection purpose must be selected explicitly"):
        dryv.app("missing-purpose").groups(core).snapshot()


def test_custom_projection_requires_an_explicit_pick() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    core.schemas({"UserShape": schema().projection(projection(models.User).custom())})

    with pytest.raises(
        AuthoringValidationError,
        match="custom projection requires an explicit non-empty pick selection",
    ):
        compile_ir(dryv.app("custom-selection").groups(core).snapshot())


def test_unregistered_reference_is_rejected() -> None:
    core = dryv.group("core")
    stray = dryv.group("stray")
    values = stray.properties({"Id": prop.string.uuid()})
    core.operations({"Get": operation().outputs(values.Id)})

    with pytest.raises(AuthoringValidationError, match="unregistered"):
        compile_ir(dryv.app("test").groups(core).snapshot())


def test_runtime_validation_rejects_invalid_default() -> None:
    core = dryv.group("core")
    values = core.properties({"Count": prop.number.integer()})
    core.schemas({"Item": schema({"count": field(values.Count).default("many")})})

    with pytest.raises(AuthoringValidationError, match="invalid"):
        compile_ir(dryv.app("test").groups(core).snapshot())


def test_schema_invariant_with_unknown_field_is_rejected() -> None:
    with pytest.raises(AuthoringValidationError, match="invariant_unresolved_field"):
        compile_ir(_cart_app("missing"))


@pytest.mark.parametrize("index", [-1, 1])
def test_schema_input_field_rejects_out_of_range_ports(index: int) -> None:
    group = dryv.group("bad-port")
    values = group.properties({"Text": prop.string()})
    request = group.schemas({"Request": schema({"title": field(values.Text)})}).Request
    find = operation().inputs(request)
    find.facets(
        http=http("GET", "/items").input(
            replace(find.input(0), index=index, field="title"), query_param("title")
        )
    )
    group.feature("Items").operation("Find", find)
    with pytest.raises(AuthoringValidationError, match="out of range"):
        compile_ir(dryv.app("bad-port").groups(group).snapshot())
