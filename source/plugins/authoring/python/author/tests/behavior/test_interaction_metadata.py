"""Interaction metadata remains available through the public typed authoring surface."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import SurfaceState, ThemeState, ViewState


def test_surface_view_part_and_theme_metadata_survives_fresh_capture() -> None:
    domain = dryv.Group("metadata")
    text = domain.property("Text", dryv.Property.string())
    read = domain.operation("Read", dryv.Operation(output=text))
    surface = domain.surface(
        "Web", dryv.Surface("web").tags("web").explain(dryv.Explanation.Kind.INFO, "Surface")
    )
    part = dryv.Present(read.output).tags("value").explain(dryv.Explanation.Kind.HINT, "Part")
    view = domain.view(
        "Detail",
        dryv.View().tags("detail").explain(dryv.Explanation.Kind.INFO, "View").part("value", part),
    )
    view.presentation("web", surface)

    class Brand(dryv.Tokens):
        background = dryv.Token.color("#ffffff")

    theme = domain.theme(
        "Brand",
        dryv.Theme(Brand, roles={"surface.background": Brand.background})
        .tags("brand")
        .explain(dryv.Explanation.Kind.INFO, "Theme"),
    )
    app = dryv.App("metadata").groups(domain).surfaces(surface).theme(theme)
    captured = app.snapshot()
    states = {
        item.name: item.state
        for item in captured.declarations
        if isinstance(item.state, (SurfaceState, ViewState, ThemeState))
    }
    assert states["Web"].tags == ("web",)
    assert states["Detail"].explanations is not None
    detail = states["Detail"]
    assert isinstance(detail, ViewState)
    assert detail.parts["value"].tags == ("value",)
    assert detail.parts["value"].explanations is not None
    assert len(detail.parts["value"].explanations) == 1
    assert states["Brand"].tags == ("brand",)
    assert app.snapshot() == captured
    part.tags("updated")
    fresh = next(item.state for item in app.snapshot().declarations if item.name == "Detail")
    assert isinstance(fresh, ViewState)
    assert fresh.parts["value"].tags == ("updated",)
    assert detail.parts["value"].tags == ("value",)


def test_nested_present_collect_and_context_targets_use_field_handles() -> None:
    domain = dryv.Group("nested_parts")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("Details")
    class Details(dryv.Schema):
        key = dryv.Field(text)
        title = dryv.Field(text)

    @domain.schema("Message")
    class Message(dryv.Schema):
        details = dryv.Field(Details)

    class Context(dryv.Context):
        key = dryv.slot(text)

    edit = domain.operation("Edit", dryv.Operation(input=Message, output=Message))
    view = dryv.View(contexts=Context)
    present = dryv.Present(edit.output).select((Message.details, Details.title))
    collect = dryv.Collect(edit.input).select((Message.details, Details.title))
    collect.bind(Details.key, view.context(Context.key), within=(Message.details,))
    domain.view("Editor", view.part("display", present).part("form", collect))
    state = next(
        item.state
        for item in dryv.App("nested_parts").groups(domain).snapshot().declarations
        if isinstance(item.state, ViewState)
    )
    display, form = state.parts["display"], state.parts["form"]
    assert display.kind == "present" and form.kind == "collect"
    assert display.source.select == (("details", "title"),)
    assert form.target.collect == (("details", "title"),)
    assert form.target.context is not None
    assert form.target.context[0].path == ("details", "key")

    with pytest.raises(dryv.AuthoringError, match="another schema"):
        present.select(Details.title)
    with pytest.raises(dryv.AuthoringError, match="distinct field paths"):
        present.select((Message.details, Details.title), (Message.details, Details.title))
    with pytest.raises(dryv.AuthoringError, match="must not be empty"):
        present.select(())
