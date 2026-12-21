"""Approval contracts: calls, waits, compensation, nested and parallel work."""

from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.workflow import Call, Fork, Join, Nested, Port, Ports, Wait, Workflow

approval = dryv.Group("approval")
Id = approval.property("Id", dryv.Property.string.uuid())


@approval.schema("Request")
class Request(dryv.Schema):
    id = dryv.Field(Id)


class RequestPort(Ports):
    request = Port(Request)


class ResultPort(Ports):
    result = Port(Request)


class Database(dryv.Stores):
    main = dryv.Store("main", execution_namespace="approval_execution")


Reserve = approval.operation("Reserve", dryv.Operation(input=Request, output=Request))
Release = approval.operation("Release", dryv.Operation(input=Request))
Notify = approval.operation("Notify", dryv.Operation(input=Request, output=Request))
Approved = approval.event("Approved", dryv.Event(payload=Request).delivery(dryv.GUARANTEED))

Notification = Workflow(inputs=RequestPort, outputs=ResultPort)
notify = Call(Notify).input(Notify.input, Notification.input(RequestPort.request))
Notification.step("notify", notify).start(notify).output(
    ResultPort.result, notify.output(Notify.output)
)
approval.workflow("Notification", Notification)

Approval = Workflow(inputs=RequestPort, outputs=ResultPort)
request = Approval.input(RequestPort.request)
reserve = Call(Reserve).input(Reserve.input, request)
reserve.compensate(Call(Release).input(Release.input, request))
wait = Wait(Approved, timeout=3600).match(Request.id, request.field(Request.id))
notification = Nested(Notification).input(RequestPort.request, wait.payload())
Approval.step("reserve", reserve).step("approval", wait).step("notification", notification)
Approval.start(reserve).transition(reserve, wait).transition(wait, notification)
Approval.output(ResultPort.result, notification.output(ResultPort.result))
Approval.on_failure("compensate").on_cancel("compensate").on_race_loss("retain")
approval.workflow("Approval", Approval)

Parallel = Workflow(inputs=RequestPort)
joined = Join(mode="all")
forked = Fork(joined)
first = Call(Notify).input(Notify.input, Parallel.input(RequestPort.request))
second = Call(Notify).input(Notify.input, Parallel.input(RequestPort.request))
Parallel.step("fork", forked).step("first", first).step("second", second).step("join", joined)
Parallel.start(forked).transition(forked, first).transition(forked, second)
Parallel.transition(first, joined).transition(second, joined)
approval.workflow("Parallel", Parallel)

# These declarations supply no executable handlers or event delivery implementation.
app = (
    dryv.App("approval")
    .groups(approval)
    .stores(Database)
    .provides(Reserve, Release, Notify)
    .access(StoreAccess(read=True, write=True))
    .execution(None, Approval, Notification, Parallel)
)
