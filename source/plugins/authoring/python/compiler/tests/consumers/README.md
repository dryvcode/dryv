# Python author/compiler regression consumers

These runnable consumers use the production `dryv.author` package. The authoring pass and
actual subprocess compilation pass are complete for the retained supported Python/TypeScript
baseline. The [finite checklist](authoring_checklist.json) maps all 1,650 retained entrypoints
to public behavior evidence; all 47 supported example roots compile. Aliases and support
contracts share evidence rather than counting as extra semantic features.

See [current acceptance and genuine restrictions](../../../../../../../docs/design/archive/python-consumer-status.md),
[compilation results](compilation_results.json), and the
[design decision](../../../../../../../docs/design/decisions/0021-python-authoring-design.md).
Runtime IR semantic correctness, independent parity, Engine/backend acceptance, installed
artifacts and generated applications are the separately agreed follow-up.

## Start with collaboration

Read these in order:

1. [Reusable values](collaboration/values.py) and [authored stores](collaboration/stores.py).
2. [Abstract task](collaboration/task_base.py), [workspace ancestor](collaboration/workspace_task.py)
   and [schemas](collaboration/models.py).
3. [Ports](collaboration/ports.py), [behavior](collaboration/behavior.py) and [application](author.py).

Schema classes describe software meaning. Storage belongs to schema facets, field relationships
remain separate from physical storage constraints, and transport belongs to operation facets.
Policies and custom operations declare contracts; they do not execute authorization or handlers.
The task dependency example explicitly documents its unsupported graph guarantee.

The [coordinated project](coordinated/author.py) demonstrates multiple provider/consumer
applications. The [maintained catalog fixture](../fixtures/catalog_app.py)
also uses public typed declarations; its independent reference remains preserved.

## Focused capability consumers

| Area                         | Examples                                                                                                                                                                                                                                      |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Properties and types         | [Property families](capability_examples/propertyfamilies.py), [property matrix](capability_examples/propertymatrix.py), [structured values](capability_examples/structured.py), [pure primitive nodes](capability_examples/typeprimitives.py) |
| Fields and schemas           | [Field contracts](capability_examples/fieldcontracts.py), [inheritance/projections](capability_examples/schemacontracts.py), [relationships](capability_examples/relationmatrix.py)                                                           |
| Storage                      | [Layouts, hooks and constraints](capability_examples/storagevariants.py), [views and index options](capability_examples/storagecontracts.py)                                                                                                  |
| Expressions and policies     | [Expression matrix](capability_examples/expressionmatrix.py), [numeric typing](capability_examples/mixednumeric.py), [explicit rule equivalents](capability_examples/ruleequivalents.py)                                                      |
| Operations and persistence   | [Operations/failures/emissions](capability_examples/operationmatrix.py), [mutations](capability_examples/mutationmatrix.py), [queries](capability_examples/querymatrix.py), [read envelopes](capability_examples/readenvelope.py)             |
| Transactions and composition | [Transaction matrix](capability_examples/transactionmatrix.py), [composition](capability_examples/compositionmatrix.py), [group-owned applications](capability_examples/groupapps.py)                                                         |
| Events and workflows         | [Workflow matrix](capability_examples/workflowmatrix.py), [approval](capability_examples/approval.py), [joins/races](capability_examples/joins.py), [nested compensation](capability_examples/nestedcompensation.py)                          |
| Interfaces and interaction   | [HTTP/WebSocket/RPC/schedules](capability_examples/interfacematrix.py), [contexts/navigation/themes](capability_examples/interactionmatrix.py)                                                                                                |

## Imports

Use concise domain imports:

```python
from dryv.author.schema import Field, Relation, Schema, relation
from dryv.author.schema import helpers as sh
from dryv.author.operation import OperationValue as Operation
from dryv.author.operation import helpers as oh
from dryv.author.http import Http, body, respond
from dryv.author.schema.role import ENTITY
```

Or use the complete facade:

```python
from dryv.author import dryv
```

Both styles use the same contracts and lowering. Declaration classes use PascalCase; mapping
actions such as `bind`, `body` and `respond` stay lowercase. Enum namespaces are singular,
including `schema.role`, `schema.purpose`, `query.filter` and `http.status`.

Projection classes use `Field.project(Source.field)` and an explicit purpose. Builder projections
are opaque typed schema handles; arbitrary selections do not invent Python attributes. `Relation`
remains directly importable. Broader source examples deliberately stay in separate modules so
the collaboration project remains readable.

## Explicit defaults and boundaries

Stores are authored once. Selection follows explicit override, nearest group default, then app
default. A sole composed store supplies the app default; multiple stores need an explicit choice
when an omitted reference requires resolution. Defaults do not create persistence, grant access,
declare effects or imply transaction participation.

Operations may omit either or both ports. Transactions retain their existing schema/projection
root contracts while supporting calls with absent/scalar/schema/array ports. HTTP mappings remain
explicit and do not change those operation contracts. Typed contexts, read shapes, field handles
and token references preserve supported value types using standard Python 3.11 typing.

Nested selections and collect targets use field handles. View context sources remain whole named
values. Dynamic record/tuple execution paths, deeper direct mutation input selectors and pure-type
usage defaults retain their documented contract restrictions. The checklist includes exact
reproducers and diagnostics rather than treating these as unfinished supported implementation.

## Run checks

From the repository root after setup:

```bash
uv run --project source/plugins/authoring/python/compiler python source/plugins/authoring/python/compiler/tests/consumers/check.py
```

This runs Ruff, both Python checkers with positive/marked-invalid consumers, and regression tests.
Existing regressions include selected Engine and independent parity evidence; that selected
coverage is preserved without claiming the broader follow-up audit is complete.

Run the full example compilation pass in the author package's interpreter:

```bash
uv run --project source/plugins/authoring/python/compiler python source/plugins/authoring/python/compiler/tests/consumers/verify_compilation.py --python source/plugins/authoring/python/author/.venv/bin/python --write-ledger
```

The driver executes the actual compiler bootstrap subprocess, decodes the snapshot, resolves
references, lowers with `compile_document`, serializes JSON and validates the serialized document with the Engine. Its report contains entrypoints,
output checksums and a source digest. Regression tests reject stale or missing compilation evidence.
After any change to the author or compiler sources or to these consumers, rerun the command above
and commit the updated `compilation_results.json` (and `authoring_checklist.json` when it changes).
The compiler preserves virtualenv executable paths and isolates different project environments.
No Platform service, database or generated application is needed.
