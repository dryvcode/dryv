# dryv-author

A dependency-free Python 3.11+ SDK for declaring software meaning. Use typed schema
classes, registered handles, explicit facets and small domain imports. The compiler captures
those declarations and lowers them to canonical Runtime IR; the SDK does not execute
handlers, evaluate authorization, generate source or choose packs and output paths.

For the runnable public project, start with [Store](../../../../examples/store/README.md) or [the Python authoring guide](../../guides/authoring/python.md). Consumer fixtures below provide additional bounded regression evidence, not additional supported application examples.

## Install and import

```bash
uv add --dev dryv-author dryv-compiler
```

The distribution is `dryv-author`; its import namespace is `dryv.author`. It can be
installed without the Engine or API. Use `author.py` for your entrypoint, because a local
`dryv.py` can shadow the shared namespace.

Choose small domain imports or the complete facade:

```python
from dryv.author.schema import Field, Relation, Schema
from dryv.author.schema import helpers as sh
from dryv.author.http import Http, RestOf

# The same underlying definitions are also available through one import.
from dryv.author import dryv
```

The old batch registration API is not a supported public interface. Schema classes declare
software meaning; they are not executable records or database row instances.

## Example

Save this as `author.py`:

```python
from dryv.author import dryv
from dryv.author.app import App
from dryv.author.http import Http, RestOf
from dryv.author.http.status import OK
from dryv.author.operation import Operation
from dryv.author.operation import helpers as oh
from dryv.author.schema import Field, Schema

users = dryv.group("users")
accounts = users.feature("Accounts")
Name = accounts.property("Name", dryv.Property.string())


@accounts.schema("User")
class User(Schema):
    name = Field(Name)


Echo = accounts.operation("Echo", Operation(input=User, output=User))
Echo.facets(
    oh.Facets(
        http=Http.post("/users/echo").req(body=RestOf(User)).res(OK)
    )
)

app = App("accounts").groups(users).provides(Echo)
```

`provides` also takes whole groups, `App("accounts").groups(users).provides(users)`, which is the same as listing every concrete operation they register.

An application gets the schemas of its groups. A value (property or enum) or an abstract schema of those groups is generated only when something the application has refers to it, so one shared group of values can serve several applications.

This declares an operation contract and an HTTP facet. Providing the contract does not
supply an executable echo handler. Facets do not register operations, grant access or change
input/output schemas. Operations can also omit either or both ports.

`dryv.author.http.status` exports standard `HTTPStatus` members, including
`CONTENT_TOO_LARGE`, `URI_TOO_LONG`, `RANGE_NOT_SATISFIABLE` and
`UNPROCESSABLE_CONTENT` on Python 3.11–3.14. The older spellings remain available
and identify the same enum objects; integer response codes are also supported.

The [collaboration example](../../../../source/plugins/authoring/python/compiler/tests/consumers/README.md)
shows schemas and inheritance, relationships, storage facets, authored stores and defaults,
policies, reads and a transaction. The coordinated and focused capability examples use these
production imports as well. The [coverage ledger](../../../design/archive/python-consumer-status.md)
tracks acceptance and precise limitations; a passing example is not full capability parity.

## Authoring errors

A mistake is reported as `file:line: Type: message`, naming your own file and line.
This includes Python errors such as `NameError` and `TypeError`, and Engine validation
of a declaration, for example an RPC operation without a feature. When a supported
call is known, the message names it: `Field(Name).optional()` rather than
`Field(Name, required=False)`, and `dryv.Operation(input=..., output=...)` rather than
chaining `.input()` or `.output()` onto an operation.

## Boundaries and defaults

- Relationships describe field meaning; storage constraints belong to schema storage facets.
- Register stores explicitly. An explicit schema store wins over the nearest group default,
  then the app default. A single composed store supplies the app default; several stores
  require an explicit default when an omitted reference needs one.
- Defaults never infer storage facets, access grants, policy requirements, effects, transaction
  participation or stronger isolation. Authentication defaults require an explicit app or group
  declaration; unconfigured projects retain the existing false fallback. Omitted transaction
  participation is forbidden.
- Contexts and read shapes are authoring declarations, not additional canonical schemas.
- Snapshot capture evaluates local hooks against fresh state. Inherited meaning comes from
  canonical inheritance, not replaying a parent's hooks against every descendant.
- Distinct UUID properties have Python `str` values. Dynamic selections and generic
  applications do not promise inferred Python attributes.

## Development

```bash
uv run ruff check src tests
uv run mypy
uv run pytest -q
```

From the repository root, `bun run typecheck:python` also runs Pyright with the package's
interpreter. `bun run check:python-packages` checks independently installed wheels and both
positive and deliberately invalid consumer typing. Published artifacts include `py.typed`.

## Keys in one call

Use the class body for a table whose keys refer to fields already in scope. A shared search rule is callable, so a field can change just one option.

```python
from dryv.author import Field, Schema, find
from dryv.author.find import CONTAINS, EQUAL
from dryv.author.storage import Storage

SEARCHABLE = find(filter=(EQUAL, CONTAINS), sort=True, search=True)

@orders.schema
class Customer(Schema):
    id = Field(identifier)
    name = Field(text).find(SEARCHABLE)
    alias = Field(text).find(SEARCHABLE(sort=False)).optional()
    facets = Storage("customers", identity=(id,))
```

A `facets()` class method can also refer to fields on the finished schema.

```python
@orders.schema
class Order(dryv.Schema):
    id = dryv.Field(identifier)
    customer_id = dryv.Field(identifier)
    number = dryv.Field(text)

    @classmethod
    def facets(cls) -> dryv.Storage:
        return dryv.Storage(
            "orders",
            identity=(cls.id,),
            unique=((cls.number,),),
            indexes=((cls.customer_id,),),
        )
```

`identity` is the ordered primary key, each entry of `unique` one unique index and each entry of `indexes` one ordinary index. A field of another schema, a repeated field or an empty key is an error. The chained `Storage("orders").identity(...)` form still works.

## Sharing a page limit

A `Keyset` may leave its fields out, so the limits are written once. Calling it completes a copy for one consumer; a partial one cannot be attached to an operation.

```python
STANDARD = dryv.Keyset(default=50, most=100)

class Orders(dryv.Operation):
    paging = STANDARD(after=Paging.after, limit=Paging.limit, items=Page.items, next=Page.next)

class Customers(dryv.Operation):
    paging = STANDARD(input=CustomerPaging, output=CustomerPage)
```

`input=` finds `after` and `limit`, and `output=` finds the one collection and a `next` or `next_cursor` field. If more than one field could fit, name it. A role already bound cannot change.

## Register an operation

Write the action once. These alternatives register the same operation. Choose one per group.

```python
from dryv.author.event import BEST
from dryv.author.http import Http, RestOf
from dryv.author.http.io import Req, Res
from dryv.author.operation import Operation
from dryv.author.rpc import Rpc

NotFound = projects.failure("NotFound")
Renamed = projects.event("Renamed", payload=View, delivery=BEST)
route = Http.patch("/{id}", Req(body=RestOf(Edit)), Res(200, View))
rpc = Rpc("projects.rename")

Rename = projects.operation(
    "Rename", input=Edit, output=View, requires=Member,
    failures=(NotFound,), emits=Renamed, facets=(route, rpc),
)
```

```python
Rename = (
    projects.operation("Rename")
    .requires(Member)
    .input(Edit)
    .output(View)
    .fails(NotFound)
    .emits(Renamed)
    .facets(route, rpc)
)
```

```python
@projects.operation
class Rename(Operation):
    input = Edit
    output = View
    requires = Member
    failures = (NotFound,)
    emits = Renamed
    facets = (route, rpc)
```

```python
Rename = (
    projects.operation("Rename", input=Edit, output=View)
    .requires(Member).fails(NotFound).emits(Renamed).facets(route, rpc)
)
```

Pass the registered handle to `api.provides(Rename)`. A named declaration exposes its operation and port handles through `Rename.value`. Write each setting once. In a class, use either `requires` or `policies`. For a combined input, `input=[OrgPath, Edit]` and `.input(OrgPath, Edit)` require distinct field names. Each transport kind can appear once.

A failure derives its code from the name, so `NotFound` gives `NOT_FOUND`. Pass an explicit code when the wire contract needs a different value. The event’s delivery follows the explicit setting or the nearest configured scope.

## Group-scope placement with inline facets

A group scope supplies the address, the shared input placement and the confirming policy. Facets written inline on a class operation inherit all three, the same as a facet attached after registration.

```python
orgs.scope.http(
    dryv.HttpScope(
        "/organizations/{organization_id}",
        input=Request(path=Open.organization_id),
        confirms=member,
        statuses={Missing: 404},
    )
)

@orgs.operation
class OpenRecord(dryv.Operation):
    input = Open
    policies = (member,)
    facets = OperationFacets(http=Http.post("/open", Request(body=Open.note)))
```

`OpenRecord` is placed at `/organizations/{organization_id}/open`, takes `organization_id` from the path confirmed by `member`, and carries the `404` status. Derive a nested address with `scope("/segment", path=...)`. Input fields keep the order they were written in, which is the order of a client's parameters.

## Reusable property declarations

Registering the same property specification under different explicit names creates independent
declaration identities. Modifiers return fresh specifications and do not change earlier registrations.
Records can reference schema classes; one- and two-member tuples preserve their member types.
Larger tuples keep canonical structure without promising inferred member attributes.

```python
from dryv.author import dryv

values = dryv.Group("values")
base = dryv.Property.temporal.instant().precision("millisecond")
Created = values.property("Created", base.past())
Recent = values.property("Recent", base.past(dryv.Property.temporal.offset(days=7)))
Soon = values.property("Soon", base.future(dryv.Property.temporal.offset(hours=2)))
Limit = values.computation("Limit", dryv.expression.value("2020-01-01"))
Date = values.property("Date", dryv.Property.temporal.date().between(min=Limit))
Score = values.property("Score", dryv.Property.number.score(min=0, max=100))
```

An offset is an authored relative constraint, not an executable clock value. Calendar components
are integers; seconds can be fractional. Components must be finite and nonnegative. Temporal
range references use registered calculations rather than property declarations. The compiler
and canonical consumers retain responsibility for restrictions on the resulting temporal meaning.

## Field-local sources and navigation

Use `Source` from `dryv.author.schema` or the identical `dryv.Source`. Source builders name
a purpose and an operation output explicitly. Inputs name operation input fields and the value
to supply; `Source.current()` means the containing field's current value.

```python
from dryv.author import dryv
from dryv.author.schema import Field, Source

domain = dryv.Group("source_example")
Text = domain.property("Text", dryv.Property.string())


class LookupInput(dryv.Input):
    value = Field(Text)


Lookup = domain.operation("Lookup", dryv.Operation(input=LookupInput, output=Text))


@domain.schema("Filter")
class Filter(dryv.Schema):
    text = Field(Text).sources(
        resolver=Source.resolve(Lookup.output).input(
            Lookup.input.field(LookupInput.value), Source.current()
        )
    )
```

`at(...)` reaches a nested field of the value an input field holds, one schema field per call:

```python
Create.input.field(CreateInput.draft).at(ProjectDraft.name)
```

`Source.value(...)`, `.resolve(...)` and `.options(...)` lower only to field source contracts.
They do not register or implement operations or grant access. Input bindings and source builders
are immutable. Use a zero-argument callback for a source or field reference declared later; callbacks
build contracts during fresh capture and do not execute application behavior.

`Field.related(via=..., inverse=..., cardinality=...)` declares navigation through an existing
field relation. `Field.defer("external.User.id", reason="Pending contract")` records an explicit
unresolved relationship as a plain typed field. It does not create a foreign key. These are
separate from ordinary `Relation` declarations and storage constraints. Related, deferred and
ordinary relations cannot be combined on one field.

Port direction and explicit input field value types are checked statically. `Source.current()`
uses the containing field's type, which is checked by canonical consumers. No source-purpose output
type equality or executable lookup behavior is inferred. Complex cyclic declarations can require
explicit field/operation annotations under standard Python typing.

### One-call numbers, times, files and enums

Each property is built in one call. The `kind` chooses the representation, and only the options of
that kind are accepted; a conflicting unit (minor units with a scale, a currency on a plain
decimal, a precision on a calendar date) is an authoring error.

```python
from dryv.author import PDF, dryv, kind, megabytes
from dryv.author.rules import Range, Size

Age = values.property("Age", dryv.Property.number(kind=kind.Integer, range=Range(min=0)))
Price = values.property("Price", dryv.Property.number(kind=kind.Decimal, precision=12, scale=2))
Cents = values.property("Cents", dryv.Property.number(kind=kind.Money, currency="KES", minor_units=True))
Birthday = values.property("Birthday", dryv.Property.temporal(kind=kind.Date, past=True))
CreatedAt = values.property("CreatedAt", dryv.Property.temporal(kind=kind.Instant, precision="millisecond"))
Contract = values.property("Contract", dryv.Property.file(kinds=(PDF,), size=Size(max=megabytes(10))))
Priority = values.property("Priority", dryv.Property.enum(PriorityEnum, ordered=True))
```

The one-call form compiles to the same property as the chained form. `Field(Name, nullable=True)`
is typed `Name | None`, like `.nullable()`.

### Generic schemas

A schema written with a type parameter is a template. `@group.schema` remembers where it lives;
each `Page[Item]` is an ordinary registered schema, created once per item type and named
`<Item><Generic>`. `Page.specialize(Item, name="SessionPage")` gives a public name. A wrong number
of arguments, an argument that is not a schema or property, a name collision and the template
itself used as a field are errors.

```python
@group.schema
class Page[Item](Paged):
    items = dryv.Field(Item).array()


class BrowsePublishers(dryv.Operation):
    output = Page[PublisherCard]  # registered as PublisherCardPage
```

## Schema and projection registration

Schema decorators and both projection registration forms accept explicit descriptions, tags,
notes and JSON examples. Examples are copied at registration; class names do not become
canonical identities automatically. Inheritance uses ordinary single subclass syntax and canonical
`extends`; only local fields and hooks are emitted for a child.

Use `schema.helpers.Array` (or `dryv.Array`) for builder projection array overrides:

```python
from dryv.author import dryv
from dryv.author.schema import helpers as sh

domain = dryv.Group("projection_example")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("User", examples=({"name": "Ada"},))
class User(dryv.Schema):
    name = dryv.Field(Text).nullable()


Selected = domain.projection(
    "Selected",
    dryv.Projection(User)
    .purpose(dryv.ProjectionPurpose.CUSTOM)
    .pick(User.name)
    .usage(User.name, nullable=False, array=sh.Array(min=1, max=3)),
)
```

Builder projection handles are accepted by fields, records, tuples and type expressions; they
support symbolic whole-value forwarding. They do not acquire inferred Python members. Use a
class projection when you need explicit typed member declarations.

A query-derived schema can select nested structured read output using typed handles:
`domain.schema("Owners", query=Tasks, selection=(TaskView.owner,))`. Root shape members and selected
field handles become the existing query-result selection path during fresh snapshot capture.
Query-derived classes have no inferred member attributes; eligibility of dynamic generic result
types remains a canonical concern. Storage views belong to storage configuration and are tracked
separately from these software schema contracts.

## Mutation values and transaction boundaries

Nullable mutation targets accept explicit null literals and compatible present input values.
Omission remains separate from null. `default_assignment(field)` refers to that same target
field's authored default; using it in an assignment to a different field is rejected.

Transaction operation calls support absent, scalar, schema, composite and array result contracts.
Transaction roots themselves retain the existing named-schema/projection input and output
requirements. Nested transaction values use typed field handles; deeper direct mutation input
paths and arbitrary record/tuple paths remain unsupported. No wrapper schemas or flattened
ports are silently created.

Review the [transaction matrix](../../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/transactionmatrix.py)
and the [capability/limitation ledger](../../../../source/plugins/authoring/python/compiler/tests/consumers/authoring_checklist.json)
for runnable declarations, current authoring checks and separate compilation status.

## HTTP placement, scopes and standard shapes

```python
from dryv.author.http import HttpScope
from dryv.author.http.io import JSON, PROBLEM

api_scope = HttpScope("/v1", req=JSON, res=JSON, errors=PROBLEM, statuses={NotFound: 404})
organizations = api_scope.scope("/organizations/{organization_id}", path=OrgPath, confirms=Member)
api.scope.http(api_scope)
group.scope.http(organizations)
projects.scope.http(organizations.scope("/projects"))
```

A feature route `Http.patch("/{id}", ...)` now has the effective address `/v1/organizations/{organization_id}/projects/{id}`. List `OrgPath` alongside the edit schema in the operation input. The policy confirms the field on the scope that placed it. Reusing a placeholder name anywhere in the effective address gives `ir.http.path_placeholder_repeated`. A route can also take a scope directly. Explicit response media and failure representations override defaults. Credentials may narrow at each level.

An HTTP route places the fields of the operation input by name. `{name}` in the address places that field in the path. Anything else is written with `Request` keywords, and `body=RestOf(Change)` takes every field written nowhere else (a field left over without it is an error, and it is refused on `GET`, `DELETE` and `HEAD`).

```python
from dryv.author.facets import RestOf
from dryv.author.http import Http, Request, Response, named

Http.patch(
    "/reports/{report_id}",
    Request(query=Change.dry_run, headers=named(Change.trace, "X-Trace"), body=RestOf(Change)),
    Response(200, Report),
)
```

`named(field, "wire-name")` writes a different wire name at the placement, and `named(field, exposed=True)` allows a sensitive value in the address. `spread(A, B)` joins schemas flat and refuses a field name in both. A scope (`HttpScope`) can carry shared placements (`input=`), success statuses by method (`success={"POST": 201}`) and an `empty` status. A nested `.scope()` inherits them. A route leaves one out with `drop=` or a whole kind with `replace=`.

A projection is a class: `@docs.projection(Draft)` over a plain class whose name is the projection's name. `purpose` is `READ`, `CREATE`, `EDIT`, `FIND`, `CUSTOM` or `KEY` (from `dryv.author.projection`); the purpose picks the fields, `pick = (...)` or `roles = (...)` picks them for `CUSTOM`, and `modify = (...)` changes them with `drop(field)`, `named(field, "name")` and a field written with usage words, tags, notes or roles (these add to the source field's). A field is out of create and edit by `.system()`, generated or context roles, out of edit by `.fixed()`, and out of read by `.hidden()`; `FIND` takes the fields with a filter, `EDIT` and `FIND` make every field optional, and `KEY` takes the identity fields of `Storage().identity(...)`. The projection description lists the reason for every field that is out. A docstring starts that description, and `tags = (...)` and `notes = (...)` describe the projection itself; `roles` on a projection class selects fields.

A `.sensitive()` field cannot be in a derived projection: `.hidden()` keeps it out of `READ`, and `CREATE` or `EDIT` of such a source needs `modify = (drop(field),)`.

A plain value on a schema class that no word reads is an error. A schema class takes fields, `tags`, `notes`, `owner`, `soft_delete`, `unknown` and `rules()`; its role is written `@group.schema(role=SchemaRole.CONFIG)`.

```python
from dryv.author.facets import drop, named
from dryv.author.projection import CREATE, CUSTOM, FIND, KEY


@docs.projection(Draft)
class DraftCard:
    purpose = CREATE
    modify = (
        drop(Draft.secret),
        named(Draft.title, "name"),
        Draft.language.optional(),
    )


@docs.projection(Draft)
class DraftRow:
    purpose = CUSTOM
    roles = (FieldRole.LISTED,)
```

A presence word on a selected field survives in both spellings, `pick = (Draft.language.optional(),)` and `modify = (Draft.language.optional(),)`. The projection field is optional while the source field stays required, nullability is inherited from the source, and every generated request and model (`optional` on the IR field) follows the projection, so a caller may leave `language` out of a `DraftCard` request.

```python
@docs.projection(Draft)
class DraftPatch:
    purpose = CUSTOM
    pick = (Draft.title, Draft.language.optional())
```

`query=RestOf(Search)` sends the leftover fields in the query string, the same way `body=RestOf(...)` sends them in the body; one field cannot be in both. `media=` names the media types a body travels as: `Req(body=RestOf(Upload), media=XML)` for a request, `Res(200, Report, media=(JSON, CSV))` for an answer. The constants `JSON`, `XML`, `CSV`, `TEXT`, `BYTES`, `JSONL`, `JSONSEQ`, `PROBLEM`, `STREAM` and `MULTIPART` come from `dryv.author.http.io`. `Res(200, SignInResult, drop=(SignInResult.session_token,))` leaves fields out of the body, and `Res(204)` (also 205, 304 and the redirect statuses 301, 302, 303, 307 and 308) with no schema sends no body; a redirect that takes its `Location` from an output field is `Res(303, location=Redirect.location)`.

```python
from dryv.author.http import Http, RestOf
from dryv.author.http.io import CSV, JSON, Req, Res

Http.get("/reports").req(query=RestOf(ReportSearch)).res(200, Report, media=(JSON, CSV))
```

### Uploads and event streams

`req=MULTIPART` sends each body field as its own part, named as the field is. It is written on a route or once on a scope (`HttpScope("/v1", req=MULTIPART)`, or `child(..., req=MULTIPART)`). A file property names its accepted media types and may limit its size.

```python
from dryv.author.http import Http
from dryv.author.http.io import MULTIPART, STREAM

Attachment = group.property("Attachment", Property.file(PDF).size(max=megabytes(10)))

Http.post("/projects/{project_id}/documents", req=MULTIPART)
Http.get("/documents/{id}/log").res(200, media=STREAM)
```

## Authentication defaults

Declare a requirement once on an application, or on a group when only that domain needs it:

```python
api = dryv.Group("api")
Register = api.operation("Register", dryv.Operation().authenticated(False))
ListUsers = api.operation("ListUsers", dryv.Operation())
app = dryv.App("accounts").authenticated().groups(api).provides(Register, ListUsers)

# Alternatively: a protected group inside a mostly public application.
admin = dryv.Group("admin").authenticated()
```

Resolution is explicit operation setting → nearest explicit group/parent setting → composing
app setting → `False`. Calling `.authenticated()` means `True`; `.authenticated(False)` is
an explicit exception. Omitting the method inherits; passing `None`, integers or strings is
invalid. App and group settings are defaults that operations can override, not mandatory
security floors. Policies remain separate explicit contracts.

The author resolves these settings against the complete graph during each snapshot. Only
the existing operation `access.authenticated` boolean is emitted; no IR contract extension
or compiler migration is needed. No handler, policy, transport facet or provision is created.
Consumers do not change requirements on a provider's operations. If multiple apps compose
a shared group with conflicting effective defaults, capture fails for each operation that
still needs a default. Set a group or operation requirement explicitly; no declaration is
duplicated or renamed. Registered declarations and earlier snapshots are never mutated.

See the [scoped example](../../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/authentication.py).

### Accepted HTTP credentials

`dryv.HttpScope` also lets an application or group limit the credentials an HTTP route
accepts. For example, with `from dryv.author.http import Bearer, Cookie`:

```python
session = Cookie("session")
app.facets(dryv.AppFacets(http=dryv.HttpScope("/", auth=(session, Bearer()))))
```

HTTP operations inherit those credentials. A group or route may narrow them, for example
with `.auth(session)` on a route. A wider list fails capture, including a child group
that adds a credential its parent excludes. When apps sharing a group specify different
lists, set a common subset on the group or route. If no such subset exists, capture fails.
Use `.authenticated()` separately to require a signed-in caller.

## Property families and derived contracts

Use a class when several named value contracts share a base. Registration preserves the
class for both standard typecheckers; it does not create executable records.

```python
from dryv.author.group import Group
from dryv.author.property import Normalize, Property
from dryv.author.schema import Field, Schema

shared = Group("shared")


@shared.property("Name")
class Name(Property[str]):
    base = Property.string().normalize(Normalize.trim()).length(min=1, max=100)
    allowEmpty = base.derive().length(min=0)
    untrimmed = base.derive().normalize(None)


@shared.property("Count")
class Count(Property[int]):
    base = Property.integer().range(min=0)
    positive = base.derive().range(min=1)


@shared.schema("Profile")
class Profile(Schema):
    name = Field(Name)
    nickname = Field(Name.allowEmpty).optional()
    previousName = Field(Name).nullable()
    middleName = Field(Name).maybe()
    quantity = Field(Count.positive)
```

`.maybe()` means `.optional().nullable()`: the value may be left out and may be empty.

`Field(Name)` references `shared.Name`; `Name.allowEmpty` references
`shared.Name.allowEmpty`. The owning group remains `shared`. An explicit alternative
such as `base.derive(name="PositiveCount")` registers `shared.PositiveCount` instead.
Registration names are authored identities; renaming a derived member changes its inferred
identity unless an explicit name preserves it. Compose every referenced family's group.

`derive()` copies the complete base contract. Length, pattern and numeric range modifiers
replace only explicitly supplied components. For example, `length(min=0)` retains the
maximum of 100; `length(max=None)` clears that bound. To replace an inherited exact length
with bounds, write `length(exact=None, min=1)`. Contradictory resolved constraints fail.
Metadata and normalization are retained unless explicitly changed. `normalize(None)` clears
normalization. Changes never mutate the base or another derived contract. Editing a base
before constructing its alternatives affects the alternatives built from it.

The family class's docstring, `tags`, `roles` and `notes` describe its `base`, not the alternatives
built from it. A description on the alternative itself uses `.description()`.

A family requires one non-derived `base`; alternatives must derive from it. Family inheritance,
reused member specifications and duplicate identities are rejected. `base` is a value contract,
not a field default. Nullability, omission and array cardinality remain field usage.
Ordinary `shared.property("Text", Property.string())` registration remains available.
The complete `dryv` facade exposes the same `Property` and `Normalize` as domain imports.

`Normalize.trim()` declares leading/trailing Unicode White_Space trimming before value
constraints; it does not transform values in the author, compiler or Engine. Packs own
application normalization and validation, and may not implement this declaration. No pack
runtime implementation is included here. Plain text preserves whitespace and permits empty
strings unless explicitly constrained. Formatted strings cannot declare this text normalization.
See the [canonical definition](../ir/properties.md#text-normalization)
for the exact character set and the
[complete family example](../../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/propertyfamilies.py)
for field usage and numeric alternatives.

## Class-style declarations

A failure, policy, event, operation, schema or property is a class whose body states it. The group
decorator registers it under the class name, so no name is written twice. A base is a class declared
with `abstract=True`; only abstract classes are parents. An abstract operation is registered with
`@docs.operation` and stays a class; the Runtime IR records it as an abstract operation and the child
as its `extends`, so the Engine merges policies, failures, events, tags, roles, notes and execution
settings (the closest value wins for single settings). A base carries no input, output or route:
the child writes those. A word an operation does not know is an error.

A property class written on a rule, `@docs.property(rule) class Title`, or on `Property.enum`,
takes its description from the docstring and also `tags`, `roles` and `notes`. The docstring
replaces a description on the rule; tags, roles and notes add to the rule's. Any other attribute
on a rule class is an error. Properties have no class bases.

Calling the rule inside the class makes a variant, registered as `Name.variant`, and the editor then
knows which options
the rule has:

```python
@docs.property(text := Property.string())
class Code:
    argument = text(pattern=Pattern(match=(r"^[^ ]*$",)))
    command = argument(length=Length(min=1))
```

A rule can also be given by keyword. `dryv.author.kind` names kinds of text and
`dryv.author.rules` groups options with several parts. A part that is left out keeps what the parent
rule says, and the chained methods stay available:

```python
from dryv.author import kind
from dryv.author.rules import Length, Range

Email = docs.property("Email", Property.string(kind=kind.Email, length=Length(max=254)))
Page = docs.property("Page", Property.integer(range=Range(min=1, max=100)))
Instant = docs.property("Instant", Property.instant(precision="millisecond"))
```

A class on `Property.enum()` lists text values; any other value is an error:

```python
@docs.property(Property.enum())
class Status:
    pending = "pending"
    done = "done"
```

```python
from dryv.author import Field, Group, Property, Schema
from dryv.author.failure import Failure
from dryv.author.operation import Operation

docs = Group("docs")


@docs.property(Property.string().length(min=1, max=200))
class Title: ...


@docs.schema
class Draft(Schema):
    title = Field(Title)


@docs.failure
class NotFound(Failure):
    """No such record."""                      # the message; the code is NOT_FOUND


@docs.operation
class Reading(Operation, abstract=True):
    tags = ("read",)
    failures = (NotFound,)


@docs.operation
class GetDraft(Reading):
    """Fetch one draft."""
    input = Draft
    output = Draft
```

A list of schemas is one flat input (`input = [OrgPath, Paging]`, the same as `spread(...)`).
Shared settings are written on the scope: `docs.scope.timeout(30)`, `docs.scope.http(Api)`,
`app.scope.unknown("reject")`.

### Tags, roles and notes

Every concept takes `tags`, `roles` and `notes`, as class attributes or as calls. Tags are free words (`dryv.author.tags` has common ones as constants), roles are words from that concept's own set (`dryv.author.roles`), and a note is a label and a text (`dryv.author.metadata`). They add up through abstract bases and are never dropped on the way to the Runtime IR or the pack context.

```python
from dryv.author.metadata import WARNING, Note
from dryv.author.roles import FailureRole
from dryv.author.tags import PUBLIC


@docs.failure
class Gone(Failure):
    """The draft was removed."""

    tags = (PUBLIC,)
    roles = (FailureRole.MISSING,)
    notes = (Note(WARNING, "Deleting a draft deletes its revisions."),)


title = Field(Text).roles(FieldRole.TITLE).tags("search").notes(NOTE, "Shown on every card.")
```

### Group and distinct

`Read(Entry).group(Entry.status, entries=count(value=Total), largest=Max(of=Entry.amount, value=Amount))` returns one row per status with a summary of each group; the keywords are the output names. `count`, `Sum`, `Average`, `Min`, `Max` take no relation field inside a group. `Read(Entry).distinct(Entry.status)` returns each status once. A pack must declare the `grouping` or `distinct` capability.

### Read bases

`Read(Draft).params(Visible).where(Draft.status == "open").abstract()` writes a base read; `Read(Draft).extends(visible_base).select(Row)` extends it, adopting its parameters. An abstract read cannot select and a concrete one must. The Engine resolves bases once.

### Error codes

An `AuthoringError` has a `code` attribute: a stable dotted name such as `ir.http.inherited_field_unknown` for the errors that have one, else `None`. The message stays readable and does not repeat the code.

### Output as a list

`output = (Item,)` (or `[Item]`) on a class operation returns a list of the item; one schema without the brackets is a single result, and more than one item is an error.

### Reads and paging on a class operation

For a record declaring `owner = Owner(account_id, SignedIn.field(Actor.account_id))`, start with `Read(Session).owned()`. Require `SignedIn` on the operation or its enclosing scope. A single owner declared on an abstract base also applies to its concrete schemas. The derived read compares the owner field with a required parameter that only the policy supplies. It retains the operation’s ownership scope. On a paged owned read without an explicit parameter class, the paging style supplies the remaining parameters from its input fields. A missing provider, competing owners or a second binding for that parameter is an error.

A class operation names its one read with `reads` and pages it with `paging`. `reads` takes a registered read (`Rows = group.read(...)`, whose result schema is written with `query=Rows`) or a bare `Read(...)`, which is registered under the operation's name. Each parameter of the read binds to the input field of the same name; a required parameter with no such field, a field of another type, or an optional field feeding a required parameter is an error. An optional parameter with no such field stays unbound.

```python
Rows = group.read("Rows", Read(Draft).params(Search).select(Draft.id)
                  .order(lambda row: (row.field(Draft.id).order(),)))

@group.operation
class ListDrafts(Operation):
    input = (Filter, Paging)
    output = Page
    reads = Rows
    paging = Keyset(after=Paging.after, limit=Paging.limit,
                    items=Page.items, next=Page.next, default=20, most=100)
```

`Keyset(after=, limit=, items=, next=, default=, most=)` and `Offset(offset=, limit=, items=, total=, echo_limit=, echo_offset=, default=, most=)` and `Pages(page=, size=, items=, total=, pages=, echo_page=, echo_size=, default=, most=)` point at fields of the input (`after`, `limit`, `offset`) and the output (`items`, `next`, `total`, `echo_limit`, `echo_offset`; the last three are the count and the page size and position that were used). The read's parameters of those names become its paging parameters, `most` is the largest page, and `default`, which needs an optional limit, the page size when the caller sends none. The output schema holds exactly the mapped fields. A bare read that selects nothing returns the projection the operation's rows are: the output, its list, or the items of the page (`items = Field(DraftCard).array()`); each projection field is read from the field it was projected from. An abstract operation may write `paging` once for its children; `reads` is written on the child. `BODY` and `LINK_HEADER` on an HTTP scope decide where the next cursor travels, and the `.cursor()` role marks the cursor field.

`Read.absent(REQUIRE)` (from `dryv.author.absent`: `SKIP`, `EMPTY`, `REQUIRE`) sets what the derived filters do when their value is not sent; `SKIP` when unset. A schema class's docstring is its description.

### Groups as classes

A group can be a class. Its name is the class name in kebab case (`Docs` is `docs`, `BillingEngine` is `billing-engine`), its docstring is its description, and `tags`, `roles` and `notes` class words describe it. A class that names an abstract group class (`abstract=True`) extends it. The class is the group: decorate with `@Docs.operation`, `@Docs.schema` and the rest, and pass it to `App.groups(Docs)`. A type checker sees the group's methods unbound on the class, so write `docs: Any = Docs` to decorate with it.

```python
class Domain(Group, abstract=True):
    tags = ("internal",)

class Docs(Domain):
    """Everything about documents."""
```

### Caller-chosen sort, search and select

`Read(...).dynamic(sort=(Params.sort, (Item.title,)), search=(Params.q, (Item.title,)), select=(Params.fields, (Item.id, Item.title)))` lets the caller sort (`title` or `-title`), search and select at request time from the fields listed. Each input is an optional parameter, `select` a list. A caller-chosen sort cannot be combined with keyset paging. A facet (`Http`, `WebSocket`, `Rpc`, `Schedule`) takes `.tags(...)`, `.roles(...)` and `.notes(kind, text)` like an operation does.

### Bounding a read

A read of many rows needs a bound: `Read(Item).most(100)` caps an unpaged read, and `page`, `keyset` or `pages` bound a paged one. A read with none of them is a compile error. TypeScript writes `readQuery.from(Item).most(100)`.

### Behavior words on a class operation

`role = OperationRole.LIST`; `scope = (Item.account_id, SignedIn, Actor.account)` (one binding, or a list of them) ties a record field to a policy value; `limit = (10, 900, trusted("client_address"))` is count, window in seconds and key (an input field or a trusted value), or a list; `once = True` remembers a repeated request for a day by the client key and the caller (`once = hours(1)` sets the time); `retry = 3` or `retry = (3, 2)` (attempts, backoff seconds); `confirm = (Command.amount,)` or a schema class names the inputs a one-time approval covers; `writes = Mutation.create(Item)` with no assignments sets each field named like an input field (`update` and `delete` select by the identity fields and `update` sets the rest).

`binds = (ById.id, SignedIn, Actor.account)` (or a list of such tuples) ties a parameter of the operation's `reads` to a policy value instead of an input field; `missing = NotFound` names the failure for a record that is not there. `custom = True` marks a handwritten body that reads and writes; `custom = ("reads", "external")` names its effects (`reads`, `writes`, `external`). A body that is a `reads` or `writes` word cannot also be `custom`.

An abstract operation base is registered once, in any group, and an operation in any group may extend it. `authenticated` is decided by the closest operation that states it: a child's `authenticated = False` overrides a base's `True`, and a base's value beats the group's default.

A handwritten list pages without a read: write `paging = Keyset(...)`, `Offset(...)` or `Pages(...)` on an operation that has no `reads`, naming its own input and output fields (`after=Ask.cursor`, `items=Page.rows`, `next=Page.next_cursor`). The IR records it as `operation.paging` (`kind`, `inputs`, `outputs`, `default_limit`, `max_limit`); no query is generated, and a read and `paging` on the operation both are an error only when the operation also pages through its read.

A class-style property (`@group.property("Cursor") class Cursor(Property[str])`) types a `Parameter` like a value-form one, `Owner(field, Policy.field(slot))` takes the slot's own value type, and a read may select an array property.

`owns = (Register.account_id,)` names the input field that owns the records an operation creates before there is a signed-in caller (registration, sign-in). The create assigns the owner from that input, and the operation needs neither `scope` nor `across`; `owns` cannot be combined with either, and the field must be a required, single-valued input.

A handwritten operation (no `reads` and no `writes`) may write `scope` on an owned record without a read, update or delete role. When the owner is created or found inside the handwritten body (sign-up, sign-in), `owns = (Session.account_id,)` may name a field of the operation's own output instead of an input; the body fills it, and the IR records it as `owns_output`.

### Conditions

`@condition` names a fact about a record. Inside it `cls` is the record, so `cls.archived_at` is its field; compare with `==`, `!=`, `<`, `<=`, `>` and `>=` against `EMPTY` (null or missing), `NOW` (the time of the request) or a plain value, and combine with `&`, `|` and `~`. The result is recorded as an expression named after the schema and the method (`InvitePending`), and `cls.pending` is that expression, so `Unique(cls.email, when=cls.pending, failure=Taken)` names it. A unique rule's condition is one empty-or-not test of a stored field, which is what an index can enforce.

```python
from dryv.author.condition import EMPTY, NOW, condition

@group.schema
class Invite(dryv.Schema):
    email = Field(Email)
    accepted_at = Field(Instant).maybe()

    @condition
    def pending(cls):
        return cls.accepted_at == EMPTY

    @classmethod
    def rules(cls):
        return (Unique(cls.email, when=cls.pending, failure=AlreadyInvited),)
```

### Streams

`output = Stream(LogLine)` on a class operation says the result is a sequence that arrives over time; each facet picks the form. `Stream(Keys)` in an input list streams that schema: the other inputs are spread as ever, and the streamed one is a single field named after its schema (`keys`), so `input = (CheckoutId, Stream(Keys))` is the fields of `CheckoutId` and a streamed `keys`.

```python
@group.operation
class TailLogs(Operation):
    output = Stream(LogLine)
```

### Class words on a schema

A schema class can say these things as class attributes, in place of `facets()`:

```python
from dryv.author.unknown import KEEP

@group.schema
class Draft(dryv.Schema):
    tags = ("content",)
    notes = (Note(Note.Kind.ADVICE, "Deleting a draft hides it."),)

    id = Field(DraftId).system()
    organization_id = Field(OrganizationId).fixed()
    archived_at = Field(Instant).system().maybe()
    title = Field(Title)

    owner = Owner(organization_id, Member.field(Actor.organization))
    soft_delete = archived_at
    unknown = KEEP

    @classmethod
    def rules(cls):
        return (Unique(cls.organization_id, cls.title, failure=TitleTaken),)
```

- `owner` is an `Owner(field, policy value)`, a field alone, or two of them in a tuple for a record that belongs to one of two owners. A field alone that is a relation to an owned schema is ownership through that relation. Any other field takes the one policy slot with the same name and property (`owner = organization_id` with a policy providing `organization_id`); none or several is an error that asks for the explicit `Owner(...)`.
- `soft_delete` names the nullable instant that marks a record deleted; write it once on a base.
- `unknown` is `REJECT`, `STRIP` or `KEEP` (from `dryv.author.unknown`) and replaces the operation's choice wherever the schema is the input.
- `rules()` returns `Unique(...)` rules and adds to the ones in `facets()`.
- `tags` and `notes` add to the ones given to `group.schema(...)`.

A word written both on the class and in `facets()` is an error: write it once. `owner = organization_id` and `soft_delete = archived_at` point at a field already written, so the word does not become a second field.

A field can carry the role `filename` (the name the caller sees for a file the schema carries) or `mediatype` (its content type): `name = Field(Title).filename()`, `kind = Field(Text).mediatype()`.

### Find

`Read(Draft).params(Scope).find(DraftFind)` filters by what a FIND projection lets a caller ask. A FIND projection has one input field per filter operator of each filtered field: `title` for `equal`, then `title_contains`, `title_starts_with`, `title_not_equal`, `title_less_than` and so on, in that order. Each field is optional and holds only the value type. `find` turns each into an optional read parameter of the same name, skipped when the caller sends none, and one condition on the field it came from. The operation lists the projection in its input, so the parameters bind by name. `find` and `where` add to each other: every condition written must hold, and a parameter name `find` derives cannot also be declared by `params`. `between` gives two optional fields, `size_from` (greater than or equal) and `size_to` (less than or equal). `in` and `not-in` give array fields, `status_in` and `status_not_in`, which feed list parameters (`Parameter(Text, array=True)`, used as `row.field(Draft.status).is_in(args.field(Params.status))`). `contains-any` and `contains-all` are not conditions of a read: query columns are stored scalars, so there is nothing to match a list against.

```python
@group.projection(Draft)
class DraftFind:
    purpose = FIND

@group.operation
class ListDrafts(Operation):
    input = (OrgPath, DraftFind, Paging)
    output = Page
    reads = Read(Draft).params(Scope).find(DraftFind).order(lambda row: (row.field(Draft.id).order(),))
    paging = Keyset(after=Paging.after, limit=Paging.limit, items=Page.items, next=Page.next, most=100)
```

### Lookups

`Storage().lookup(by=(Draft.organization_id, Draft.status), order=Draft.created_at)` says how drafts are looked up. It is intent only: a pack chooses the index, sort key or partition. Once a Schema declares a lookup, a read of it that filters by no leading key, index or lookup field gets the warning `ir.query.no_lookup`.

```python
@classmethod
def facets(cls):
    return SchemaFacets(storage=Storage("drafts").identity(cls.id)
                        .lookup(by=(cls.organization_id, cls.status), order=cls.created_at)
                        .lookup(by=(cls.organization_id, cls.title)))
```

### Cost

An operation or a read says how much it costs to run with `cost = CHEAP` or `cost = COSTLY` (or `.cost(CHEAP)` on the value form). Packs and docs may use it, for example to cache or to queue. It is stored as the role word `cheap` or `costly`, so it shows up in `roles` in the Runtime IR and the pack context. A child's cost replaces its base's, and one concept is never both.

```python
from dryv.author.roles import CHEAP, COSTLY


@docs.operation
class ExportDrafts(Reading):
    """Every draft of the organisation as one file."""

    cost = COSTLY
```

## Enum class registration

Pass `Property.enum` without parentheses to register the decorated enum class directly:

```python
from enum import StrEnum

from dryv.author.group import Group
from dryv.author.property import Property
from dryv.author.schema import Field, Schema


reviews = Group("reviews")


@reviews.property("Status", Property.enum)
class Status(StrEnum):
    pending = "pending"
    approved = "approved"


@reviews.schema("Review")
class Review(Schema):
    status = Field(Status).default(Status.pending)
```

Here `reviews` is a group or feature. The decorator returns the original class, preserving
members, autocomplete and `Field[Status]` typing. The explicit registration name determines
canonical identity. Standard `Enum`, `StrEnum` and numeric enums use the existing enum value
rules. Integer and floating-point enum values remain subject to those rules.

Only the existing `Property.enum` builder is accepted in this decorator form; arbitrary
callbacks are rejected. An enum class can be registered once. Duplicate enum identities,
class reuse and unregistered class usage fail during authoring; uncomposed references fail
capture. Registration status is a runtime check, not something standard Python typecheckers
can prove. A failed registration does not bind the class. Snapshots use the same ordinary enum
contracts as direct registration, without an enum-class registry in Runtime IR.

Existing forms remain supported: `Status = reviews.property("Status", Property.enum(StatusValue))`
for an explicit handle (including member metadata), direct scalar registrations, and
`@reviews.property("Name")` on `Property[str]` families. The facade exposes the same behavior
through `dryv.Property`, `dryv.Field` and `dryv.field`.

## Replay protection

```python
submit.idempotent_by(
    submit.input.field(Input.draft).at(Draft.reference),
    boundary=member.field(Actor.tenant),
    retention=3600,
)
refresh.idempotent_by("client", boundary="caller", retention=60)
```

The first operation uses a required input field within a trusted tenant. The second uses a separate client key for each caller. Both require explicit retention in seconds. See [replay protection](../ir/operations.md#replay-protection) for conflicts and expiry.

## Shared settings

`Retry`, `Timeout`, `Cache`, `Limit` and `Once` are immutable values. Build one, check it once, and apply it to any number of operations; a setting written on the operation afterwards overrides the shared one.

```python
from dryv.author import Retry, Timeout

STANDARD_RETRY = Retry(attempts=4, backoff=2, growth="exponential", ceiling=30, deadline="call")

sync = reports.operation("Sync", dryv.Operation().retry(STANDARD_RETRY).timeout(Timeout(20)))
push = reports.operation("Push", dryv.Operation().use(STANDARD_RETRY))
once = reports.operation("Once", dryv.Operation().retry(max_attempts=2))
```

`growth="exponential"` doubles each wait and needs at least three attempts, `ceiling` caps one wait, and `deadline` says whether the timeout bounds each `"attempt"` or the whole `"call"`. A bad value fails when the setting is built, not when an operation uses it. Retrying a write is still rejected unless the operation is repeatable.

## Timeouts and retries

```python
app.timeout(30)
reports.timeout(10).retry(max_attempts=3, backoff=1)
export.timeout(60).retry(max_attempts=1)
```

The reports feature allows three attempts including the first. The export operation overrides both settings and allows one attempt of up to 60 seconds. See [timeouts and retries](../ir/operations.md#timeouts-and-retries) for the safety checks applied after inheritance.

## Conditions and text matching

`where` takes plain conditions that must all hold. Group them with `AllOf`, `AnyOf` and `Not` from `dryv.author.query`; groups nest without limit. A field offers `equal`, `not_equal`, `compare(...)` for ordering, `null`, `literal`, and for text `contains`, `starts` and `ends`.

```python
from dryv.author.query import AllOf, AnyOf, Not

found = group.read(
    "Found",
    dryv.Read(Item)
    .params(Params)
    .select(Item.id)
    .where(
        lambda row, args: (
            AnyOf(
                AllOf(
                    row.field(Item.title).contains(args.field(Params.q)),
                    row.field(Item.owner).starts(args.field(Params.q)),
                ),
                Not(row.field(Item.owner).not_equal(args.field(Params.caller))),
            ),
        )
    ),
)
```

An empty `AllOf()` or `AnyOf()` is an error. See [read conditions](../ir/operations.md#read-conditions).

### Text and null checks in expressions

An expression value has the same checks as a read condition: `is_null()`, `is_not_null()`, `is_empty()`, `exists()`, and for text `contains`, `starts_with` and `ends_with`. Text matches are case-sensitive, and a null value or operand is unknown rather than false. `unknown("true")` on an expression declaration says what an unknown result means where it decides something; omission means false.

```python
expr = dryv.expression

nickname = expr.context("value", "nickname")
is_staff = (
    nickname.starts_with("staff-") & ~nickname.is_empty()
).unknown("false")
```

A persistence check lowers `is_null`, `is_empty` and the text matches. `exists()` names a related record, so a check that uses it is refused with a diagnostic; use it in a policy or condition.

## Aggregates

A read shape selects totals over a relation with `dryv.Sum`, `dryv.Min`, `dryv.Max`, `dryv.Average` and `dryv.Exists`, next to `dryv.count`. Each names the relation field, the `target` schema, the field to aggregate (`of`) and the property of the result.

```python
@dryv.shape(source=Account)
class AccountRow(dryv.Shape):
    name = dryv.column(Account.name)
    balance = dryv.Sum(Entry.account, target=Entry, of=Entry.amount, value=Amount, reverse=True)
    used = dryv.Exists(Entry.account, target=Entry, value=Flag, reverse=True)
```

See [aggregates and exists](../ir/operations.md#aggregates-and-exists).

## Ranked search

Use a text parameter and the root entity's searchable fields. Here `Params.sort` is a
required enum with values `relevance` and `name`. The query returns only the selected
fields. It can search the body without returning it.

```python
find = group.read(
    "Find",
    dryv.Read(Item)
    .params(Params)
    .select(Item.id, Item.title)
    .full_text(
        Params.q,
        Item.title,
        Item.body,
        facets={"kinds": Item.kind},
        sort=Params.sort,
        orders=lambda row: {
            "relevance": row.relevance(),
            "name": row.field(Item.title).order(),
        },
    )
    .keyset(limit=Params.limit, after=Params.after, maximum=50),
)
```

Bind the operation's inputs with `dryv.bind`. Map the result using
`dryv.Read.Envelope(rows=Results.rows, next=Results.next, total=Results.total, facets=Results.counts)`.
Use `counts` or another available field name since Python reserves `facets` for the
schema method. See [bucket values and counts](../ir/operations.md#ranked-search-and-facet-counts).

## What an app may touch

In a project containing both apps, `api.relays(ReadFile, GetJob, policies=(DeviceOwner,))` resolves exactly one other provider per listed operation. A missing or ambiguous provider fails capture. The Engine checks the relay authorization and the selected provider. Approval targets keep exact approval. To select one provider explicitly use `AppAccess`.

`App.access` lists the stores an app uses and the operations it calls on other apps:

```python
from dryv.author.access import AppAccess, StoreAccess

api = app.App("api").access(
    StoreAccess(Database.main, read=True, write=True),
    AppAccess(worker, operations=(Run,)),
    AppAccess(worker, operations=(Restart,), relay=True, policies=[DeviceOwner]),
)
```

- `StoreAccess` grants only what you write; at least one of `read` and `write` is required. With no store it means the app's default store.
- `AppAccess` lists the operations explicitly, so a provider gaining an operation changes nothing for its callers.
- `relay=True` forwards the operations and requires `policies`, checked before the provider's own.
