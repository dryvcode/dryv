"""Three outcomes from one request, including a header-only redirect."""

from typing import ClassVar

from dryv.author import dryv
from dryv.author.http import Etag, Http, IfMatch, Req, Response, RestOf, named
from dryv.author.operation import Operation
from dryv.author.rpc import Rpc

group = dryv.Group("desk")
text = group.property("Text", dryv.Property.string())


@group.schema("Receipt")
class Receipt(dryv.Schema):
    id = dryv.field(text)


@group.schema("Job")
class Job(dryv.Schema):
    ticket = dryv.field(text)


@group.schema("Redirect")
class Redirect(dryv.Schema):
    nextUrl = dryv.field(text)


result = group.property(
    "Result",
    dryv.Property.union(
        discriminant="kind",
        members=(
            dryv.Variant("ready", Receipt),
            dryv.Variant("pending", Job),
            dryv.Variant("moved", Redirect),
        ),
    ),
)
follow = dryv.Operation(output=result)
follow.facets(
    dryv.OperationFacets(
        http=Http.get(
            "/follow",
            Response.of(200, Receipt, member="ready")
            .or_(202, Job, member="pending")
            .or_(307, location=Redirect.nextUrl, member="moved"),
        )
    )
)
endpoint = group.feature("Tickets").operation("Follow", follow)
number = group.property("Version", dryv.Property.integer())
flag = group.property("Flag", dryv.Property.boolean())


@group.schema
class Edit(dryv.Schema):
    record_id = dryv.Field(text)
    request_id = dryv.Field(text)
    version = dryv.Field(number)
    title = dryv.Field(text)
    note = dryv.Field(text).nullable()
    notify_members = dryv.Field(flag)


stale = group.failure("Stale", "VERSION_CONFLICT")
records = group.feature("Records")
rename = records.operation(
    "Rename",
    input=Edit,
    output=Edit,
    failures=stale,
    facets=dryv.OperationFacets(
        http=Http.patch(
            "/records/{itemId}",
            Req(path=named(Edit.record_id, "itemId"), body=RestOf(Edit)),
        )
        .res(200)
        .failure(stale, status=409),
        rpc=Rpc("records.edit"),
    ),
)


@group.schema
class ArchiveRequest(dryv.Schema):
    record_id = dryv.Field(text)
    revision = dryv.Field(text).optional()


@group.schema
class Archived(dryv.Schema):
    revision = dryv.Field(text)


archive = records.operation(
    "Archive",
    input=ArchiveRequest,
    output=Archived,
    failures=stale,
    facets=dryv.OperationFacets(
        http=Http.post(
            "/records/{itemId}/archive",
            Req(
                path=named(ArchiveRequest.record_id, "itemId"),
                headers=IfMatch(ArchiveRequest.revision),
            ),
            Response(200, Archived, headers=Etag(Archived.revision)),
        ).failure(stale, status=412)
    ),
)


@group.schema
class Ask(dryv.Schema):
    after = dryv.Field(text).optional()
    limit = dryv.Field(number).optional()


@group.schema
class Page(dryv.Schema):
    items = dryv.Field(result).array()
    next = dryv.Field(text).optional()


@group.feature("Catalog").operation
class Browse(Operation):
    input = Ask
    output = Page
    custom = ("external",)
    paging: ClassVar[dryv.Keyset] = dryv.Keyset(
        after=Ask.after,
        limit=Ask.limit,
        items=Page.items,
        next=Page.next,
        default=2,
        most=3,
    )
    facets = dryv.OperationFacets(
        http=dryv.http.get("/catalog").input(query=[Ask.limit, Ask.after])
    )


app = dryv.App("tickets").groups(group).provides(endpoint, rename, archive, Browse)
