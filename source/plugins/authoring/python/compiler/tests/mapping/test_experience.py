from __future__ import annotations

from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import port as port
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.interaction.interaction import input_from as input_from
from dryv.author.modules.interaction.interaction import output_from as output_from
from dryv.author.modules.interaction.interaction import part as part
from dryv.author.modules.interaction.interaction import surface as surface
from dryv.author.modules.interaction.interaction import view as view
from dryv.author.modules.interaction.theme import theme as theme
from dryv.author.modules.interaction.theme import theme_mode as theme_mode
from dryv.author.modules.interaction.theme import token as token
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema
from dryv.engine.contracts.semantic.interfaces.experience import CollectPart, PresentPart

from dryv.compiler.modules.lowering import compile_ir


def test_portable_experience_lowers_to_canonical_runtime_ir() -> None:
    core = dryv.group("core")
    values = core.properties({"Text": prop.string()})
    models = core.schemas({"User": schema({"name": field(values.Text)})})
    create_user = operation().inputs(port("body", models.User)).outputs(user=models.User)
    open_create = operation()
    operations = core.operations({"CreateUser": create_user, "OpenCreate": open_create})
    surfaces = core.surfaces({"Web": surface.web()})
    create_views = core.views(
        {
            "Create": view()
            .parts({"form": part.collect(input_from(create_user.input(0))).flow("overlay")})
            .presentation("web", surfaces.Web)
        }
    )
    list_views = core.views(
        {
            "List": view()
            .parts(
                {
                    "users": part.present(output_from(create_user.output(0))).collection("table"),
                    "create": part.invoke(operations.OpenCreate).emphasis("primary"),
                }
            )
            .presentation("web", surfaces.Web, layout="master-detail", peers=[create_views.Create])
        }
    )
    themes = core.themes(
        {
            "Brand": theme(
                {
                    "ink": token.color("#10201a"),
                    "paper": token.color("#f7fbf9"),
                    "inkAlias": token.alias("color", "ink"),
                },
                {
                    "content.primary": "inkAlias",
                    "surface.background": "paper",
                },
                {"dark": theme_mode({"surface.background": "ink"}, color_scheme="dark")},
            )
        }
    )
    app = (
        dryv.app("portable-experience")
        .groups(core)
        .surfaces(surfaces.Web)
        .theme(themes.Brand)
        .destination("users", list_views.List)
        .destination("create", create_views.Create, presentation="web")
        .transition(
            "create-user",
            "users",
            "create",
            operation=operations.OpenCreate,
            kind="overlay",
        )
    )

    ir = compile_ir(app.snapshot())

    users = ir.views["core.List"].parts["users"]
    form = ir.views["core.Create"].parts["form"]
    assert isinstance(users, PresentPart) and users.collection == "table"
    assert isinstance(form, CollectPart) and form.flow == "overlay"
    assert ir.applications["portable-experience"].theme is not None
    assert ir.themes["core.Brand"].modes["dark"].color_scheme == "dark"
