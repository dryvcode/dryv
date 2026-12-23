"""Typed contexts, nested part selections, navigation and all supported theme token kinds."""

from dryv.author import dryv
from dryv.author.interaction import Collect, Invoke, Present, Surface, View
from dryv.author.theme import Color, Mode, Theme, Token, Tokens

domain = dryv.Group("interactionmatrix")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("Details")
class Details(dryv.Schema):
    key = dryv.Field(Text)
    title = dryv.Field(Text)


@domain.schema("Message")
class Message(dryv.Schema):
    details = dryv.Field(Details)


class Context(dryv.Context):
    key = dryv.slot(Text)
    message = dryv.slot(Message)


class Arguments(dryv.Input):
    key = dryv.Field(Text)


Get = domain.operation("Get", dryv.Operation(input=Arguments, output=Message))
Update = domain.operation("Update", dryv.Operation(input=Message, output=Message))
Archive = domain.operation("Archive", dryv.Operation(input=Arguments))
Web = domain.surface(
    "Web", Surface("web").description("Web contracts").tags("web").notes("note", "Web surface")
)
Mobile = domain.surface("Mobile", Surface("mobile"))
Desktop = domain.surface("Desktop", Surface("desktop"))
CommandLine = domain.surface("CommandLine", Surface("cli"))
Embedded = domain.surface("Embedded", Surface("embedded"))

Detail = (
    View(contexts=Context)
    .role("detail")
    .description("Detail view")
    .tags("detail")
    .notes("note", "View metadata")
)
Detail.part(
    "display",
    Present(Get.output)
    .select((Message.details, Details.key), (Message.details, Details.title))
    .bind(Get.input.field(Arguments.key), Detail.context(Context.key))
    .collection("table")
    .description("Record presentation")
    .tags("display")
    .notes("advice", "Display metadata"),
)
Detail.part(
    "form",
    Collect(Update.input)
    .select((Message.details, Details.title))
    .bind(Details.key, Detail.context(Context.key), within=(Message.details,))
    .flow("inline")
    .description("Collect a title, supply the key from context"),
)
Detail.part(
    "archive",
    Invoke(Archive)
    .bind(Archive.input.field(Arguments.key), Detail.context(Context.key))
    .emphasis("danger"),
)
Detail.part(
    "save", Invoke(Update).bind(Update.input, Detail.context(Context.message)).emphasis("primary")
)
domain.view("Detail", Detail)
DetailWeb = Detail.presentation("web", Web, layout="flow")

List = domain.view(
    "List", View().role("list").part("records", Present(Update.output).collection("list"))
)
ListWeb = List.presentation("web", Web, layout="master-detail", peers=(Detail,))
Overlay = domain.view(
    "Overlay", View().role("form").part("form", Collect(Update.input).flow("overlay"))
)
OverlayWeb = Overlay.presentation("web", Web, layout="flow")
Destination = domain.view(
    "Destination", View().role("wizard").part("form", Collect(Update.input).flow("destination"))
)
Dashboard = domain.view("Dashboard", View().role("dashboard"))
Search = domain.view("Search", View().role("search"))


class Brand(Tokens):
    # Deferred alias resolves against the complete collection, not declaration order.
    accent = Token.alias(lambda: Brand.blue)
    blue: Token[Color] = Token.color("#3366ff")
    white = Token.color("#ffffff")
    black = Token.color("#111111")
    spacing = Token.dimension(8)
    relative = Token.dimension(1, "rem")
    font = Token.font("Inter", "sans-serif")
    weight = Token.weight(600)
    duration = Token.duration(150)
    easing = Token.easing(0.2, 0.0, 0.4, 1.0)
    opacity = Token.number(0.8)
    shadow = Token.shadow(color="#00000044", x=0, y=2, blur=8, spread=0)


BrandTheme = domain.theme(
    "Brand",
    Theme(
        Brand,
        roles={
            "content.primary": Brand.black,
            "content.inverse": Brand.white,
            "surface.background": Brand.white,
            "surface.elevated": Brand.white,
            "action.primary": Brand.blue,
            "action.danger": Brand.blue,
            "border.default": Brand.black,
            "focus.indicator": Brand.blue,
            "content.muted": Brand.black,
            "surface.sunken": Brand.white,
            "surface.glass": Brand.white,
            "surface.glassStrong": Brand.white,
            "border.glass": Brand.black,
            "action.accent": Brand.accent,
            "status.success": Brand.blue,
        },
        modes={
            "light": Mode(
                {"surface.background": Brand.white},
                scheme="light",
                contrast="standard",
                density="comfortable",
            ),
            "dark": Mode(
                {"surface.background": Brand.black},
                scheme="dark",
                contrast="more",
                density="compact",
            ),
        },
    )
    .description("All supported token kinds")
    .tags("brand")
    .notes("note", "Theme metadata"),
)
app = (
    dryv.App("interactionmatrix")
    .groups(domain)
    .surfaces(Web, Mobile, Desktop, CommandLine, Embedded)
    .theme(BrandTheme)
    .destination("list", List, presentation=ListWeb)
    .destination("detail", Detail, presentation=DetailWeb)
    .destination("overlay", Overlay, presentation=OverlayWeb)
    .transition("open", "list", "detail")
    .transition("overlay", "detail", "overlay", kind="overlay")
    .transition("save", "overlay", "detail", operation=Update)
)
