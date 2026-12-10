"""Purpose and selection semantics checked against the official compiler and Engine."""

import pytest
from dryv.author import dryv
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import projection as native_projection
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.compiler.modules.lowering import compile_ir
from dryv.compiler.modules.resolution.index import AuthoringValidationError
from dryv.engine.modules.semantic.serialization import semantic_ir_digest


@pytest.mark.parametrize("purpose", list(dryv.ProjectionPurpose))
def test_projection_class_and_builder_match_independent_official_declarations(
    purpose: dryv.ProjectionPurpose,
) -> None:
    group = dryv.group("projectioncoverage")
    text = group.property("Text", dryv.property.string())

    @group.schema("Source")
    class Source(dryv.Schema):
        id = dryv.field(text).system()
        title = dryv.field(text).query(filter=(dryv.Filter.EQUAL,))

    @group.projection("Class", source=Source, purpose=purpose)
    class Selected(dryv.Schema):
        label = dryv.Field.project(Source.title).nullable().optional()

    builder = (
        dryv.Projection(Source)
        .purpose(purpose)
        .pick(Source.title)
        .rename(Source.title, "label")
        .usage(Source.title, optional=True, nullable=True)
    )
    selected = group.projection("Builder", builder)
    operation = group.operation("UseBuilder", dryv.Operation(input=selected))
    actual = compile_ir(dryv.app("projectioncoverage").groups(group).provides(operation).snapshot())
    legacy = native_dryv.group("projectioncoverage")
    props = legacy.properties({"Text": native_prop.string()})
    schemas = legacy.schemas(
        {
            "Source": native_schema(
                {
                    "id": native_field(props.Text).system(),
                    "title": native_field(props.Text).query(filter=("equal",)),
                }
            )
        }
    )
    for name in ("Class", "Builder"):
        legacy.schemas(
            {
                name: native_schema().projection(
                    native_projection(schemas.Source)
                    .purpose(purpose.value)
                    .pick("title")
                    .rename({"title": "label"})
                    .usage("title", optional=True, nullable=True)
                )
            }
        )
    # Compare independent canonical projections rather than unrelated operation registrations.
    expected = compile_ir(native_dryv.app("projectioncoverage").groups(legacy).snapshot())
    for name in ("Class", "Builder"):
        assert (
            actual.schemas[f"projectioncoverage.{name}"]
            == expected.schemas[f"projectioncoverage.{name}"]
        )
    assert not Source.title.spec.to_state().nullable
    assert Selected.label.spec.to_state().nullable
    builder.usage(Source.title, nullable=False)
    assert actual.schemas["projectioncoverage.Builder"].projection is not None


def test_projection_purpose_and_selection_failures() -> None:
    group = dryv.group("projectionfailures")
    text = group.property("Text", dryv.property.string())

    @group.schema("Source")
    class Source(dryv.Schema):
        id = dryv.field(text).system()
        title = dryv.field(text)

    with pytest.raises(ValueError, match="purpose"):
        group.projection("Missing", dryv.Projection(Source).pick(Source.title))
    with pytest.raises(native_AuthoringError, match="combine"):
        dryv.Projection(Source).pick(Source.id).omit(Source.title)
    with pytest.raises(native_AuthoringError, match="unique"):
        dryv.Projection(Source).pick(Source.title, Source.title)
    group.projection(
        "Invalid", dryv.Projection(Source).purpose(dryv.ProjectionPurpose.CREATE).pick(Source.id)
    )
    with pytest.raises(AuthoringValidationError, match="purpose create cannot select"):
        compile_ir(dryv.app("projectionfailures").groups(group).snapshot())


def test_omit_and_builder_registration_are_detached() -> None:
    group = dryv.group("omit")
    text = group.property("Text", dryv.property.string())

    @group.schema("Source")
    class Source(dryv.Schema):
        id = dryv.field(text)
        title = dryv.field(text)

    builder = dryv.Projection(Source).purpose(dryv.ProjectionPurpose.READ).omit(Source.id)
    group.projection("Selected", builder)
    app = dryv.app("omit").groups(group)
    first = compile_ir(app.snapshot())
    builder.omit(Source.title)
    assert semantic_ir_digest(first) == semantic_ir_digest(compile_ir(app.snapshot()))
    projection = first.schemas["omit.Selected"].projection
    assert projection is not None and set(projection.fields) == {"title"}


def test_projection_policies_follow_purpose_and_modifiers_remain_local() -> None:
    group = dryv.Group("projectionpolicies")
    text = group.property("Text", dryv.Property.string())
    allowed = group.expression("Allowed", dryv.expression.value(True))
    reader = group.policy("Reader", rule=allowed)
    writer = group.policy("Writer", rule=allowed)

    @group.schema("Source")
    class Source(dryv.Schema):
        name = dryv.Field(text).policy(read=reader, write=writer)
        created = dryv.Field(text).create_only()

    @group.projection(
        "Read", source=Source, purpose=dryv.ProjectionPurpose.READ, policies=(reader,)
    )
    class Read(dryv.Schema):
        name = dryv.Field.project(Source.name).optional().required()

    group.projection(
        "Create",
        dryv.Projection(Source)
        .pick(Source.name)
        .purpose(dryv.ProjectionPurpose.CREATE)
        .policies(writer),
    )
    actual = compile_ir(dryv.App("projectionpolicies").groups(group).snapshot())
    read = actual.schemas["projectionpolicies.Read"].projection
    assert read is not None and read.fields["name"].optional is False
    assert not Source.name.spec.to_state().optional
    with pytest.raises(native_AuthoringError, match="Projected fields"):
        dryv.Field.project(Source.name).system()
    group.projection(
        "InvalidEdit",
        dryv.Projection(Source).purpose(dryv.ProjectionPurpose.EDIT).pick(Source.created),
    )
    with pytest.raises(AuthoringValidationError, match="purpose edit cannot select"):
        compile_ir(dryv.App("projectionpolicies").groups(group).snapshot())


def test_projection_rejects_other_enum_kinds_even_when_wire_values_match() -> None:
    from typing import cast

    group = dryv.Group("enumownership")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Source")
    class Source(dryv.Schema):
        value = dryv.Field(text)

    wrong = cast(dryv.ProjectionPurpose, dryv.SchemaRole.QUERY)
    with pytest.raises(native_AuthoringError, match="ProjectionPurpose"):
        dryv.Projection(Source).purpose(wrong)
