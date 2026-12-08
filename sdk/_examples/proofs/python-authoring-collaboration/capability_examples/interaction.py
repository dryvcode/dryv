"""List/detail and edit contracts, navigation, and a typed light/dark theme."""

from authoring_preview import dryv
from authoring_preview.interaction import Collect, Invoke, Present, Surface, View
from authoring_preview.theme import Mode, Theme, Token, Tokens

ui = dryv.Group("interaction")
Id = ui.property("Id", dryv.Property.string.uuid())
Text = ui.property("Text", dryv.Property.string())


@ui.schema("Task")
class Task(dryv.Schema):
    id = dryv.Field(Id)
    title = dryv.Field(Text)


GetTasks = ui.operation("GetTasks", dryv.Operation(output=Task))
Update = ui.operation("Update", dryv.Operation(input=Task, output=Task))
Refresh = ui.operation("Refresh", dryv.Operation())
Web = ui.surface("Web", Surface("web"))
TaskList = ui.view("TaskList", View().part("tasks", Present(GetTasks.output).collection("table")))
TaskDetail = ui.view("TaskDetail", View().part("task", Present(Update.output)))
EditTask = ui.view(
    "EditTask",
    View().part("form", Collect(Update.input).select(Task.id, Task.title).flow("destination")),
)
TaskList.part("refresh", Invoke(Refresh).emphasis("normal"))
ListWeb = TaskList.presentation("web", Web, layout="master-detail", peers=(TaskDetail,))
DetailWeb = TaskDetail.presentation("web", Web)
EditWeb = EditTask.presentation("web", Web)


class Brand(Tokens):
    white = Token.color("#ffffff")
    black = Token.color("#111111")
    background = Token.alias(white)
    spacing = Token.dimension(8)
    body = Token.font("system-ui")


BrandTheme = ui.theme(
    "Brand",
    Theme(
        Brand,
        roles={"surface.background": Brand.background, "content.primary": Brand.black},
        modes={
            "dark": Mode(
                {"surface.background": Brand.black, "content.primary": Brand.white}, scheme="dark"
            )
        },
    ),
)
app = (
    dryv.App("interaction")
    .groups(ui)
    .provides(GetTasks, Update, Refresh)
    .surfaces(Web)
    .theme(BrandTheme)
    .destination("tasks", TaskList, presentation=ListWeb)
    .destination("detail", TaskDetail, presentation=DetailWeb)
    .destination("edit", EditTask, presentation=EditWeb)
    .transition("open", "tasks", "detail")
    .transition("edit", "detail", "edit")
    .transition("save", "edit", "detail", operation=Update)
)
