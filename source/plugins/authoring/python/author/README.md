# dryv-author

A dependency-free Python 3.11+ SDK for declaring software meaning. Use typed schema
classes, registered handles, explicit facets and small domain imports. The compiler captures
those declarations and lowers them to canonical Runtime IR; the SDK does not execute
handlers, evaluate authorization, generate source or choose packs and output paths.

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
from dryv.author.http import Http, body, respond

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
from dryv.author.http import Http, body, respond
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
        http=Http.post("/users/echo").input(Echo.input, body()).output(Echo.output, respond(OK))
    )
)

app = App("accounts").groups(users).provides(Echo)
```

This declares an operation contract and an HTTP facet. Providing the contract does not
supply an executable echo handler. Facets do not register operations, grant access or change
input/output schemas. Operations can also omit either or both ports.

The [collaboration example](../../../../../sdk/_examples/proofs/python-authoring-collaboration/README.md)
shows schemas and inheritance, relationships, storage facets, authored stores and defaults,
policies, reads and a transaction. The coordinated and focused capability examples use these
production imports as well. The [coverage ledger](../../../../../sdk/_examples/proofs/python-authoring-collaboration/STATUS.md)
tracks acceptance and precise limitations; a passing example is not full capability parity.

## Boundaries and defaults

- Relationships describe field meaning; storage constraints belong to schema storage facets.
- Register stores explicitly. An explicit schema store wins over the nearest group default,
  then the app default. A single composed store supplies the app default; several stores
  require an explicit default when an omitted reference needs one.
- Defaults never introduce storage facets, access, authorization, effects, transaction
  participation or stronger isolation. Omitted transaction participation is forbidden.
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
