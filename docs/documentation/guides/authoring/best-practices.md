# Writing good contracts

Advice for people and agents authoring with Dryv. Examples are Python.

## 1. The shape of a contract

```text
application → group → feature → operation → how it is reached (HTTP, RPC, …)
```

**The operation is the unit.** Its input, output, role, sign-in, policies, rate limit and failures belong to it. A route or RPC name is one way to reach it, attached as a facet. Never start from the route.

```python
SignUp = sign_in.operation(
    "SignUp",
    dryv.Operation(input=SignUpInput)
    .authenticated(False)
    .rate_limit(limit=20, window=HOUR, key=trusted("client_address"))
    .failures(HandleTaken, RateLimited),
)
from dryv.author.http import REMAINING

SignUp.facets(
    dryv.OperationFacets(http=dryv.http.post("/auth/sign-up").input(body=REMAINING))
)
```

(Every input field is placed: `body=REMAINING` takes the fields written nowhere else.)

## 2. Core meaning and facets

Dryv stays neutral. Keep the two apart:

| Core meaning                                                                   | Facet: one way core meaning is realised                              |
| ------------------------------------------------------------------------------ | -------------------------------------------------------------------- |
| Schema: fields, extension, projection                                          | `storage` (a schema is not a table)                                  |
| Operation: role, input, output, failures, events, access, execution, behaviour | `http`, `websocket`, `rpc`, `schedule` (an operation is not a route) |
| Group and Feature: how meaning is organised                                    | Scope facets such as an HTTP root or a storage namespace             |

- An operation is complete with no facet. A workflow, an event listener, a view or handwritten code can use it.
- Anything true of only one transport or store (paths, statuses, indexes) belongs in its facet, never on the core declaration.
- Attach facets so that adding or removing one never changes the core declaration.

## 3. Before writing a helper

Do not wrap Dryv in your own functions. A helper hides what an operation is, loses type checking and teaches readers a second language. Look for the Dryv feature first:

| You want                                          | Use                                                                                                     |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| The same statuses for failures on many operations | `dryv.FailureProfile().http(dryv.map_failure(NotFound, 404))`, then `feature.failure_defaults(profile)` |
| Sign-in required everywhere                       | `dryv.App(...).authenticated()`, then `.authenticated(False)` on public operations                      |
| A policy the application decides                  | `group.policy("Name")`, with no rule                                                                    |
| One database schema name for a group              | `group.scope.storage(dryv.StorageScope(namespace="…"))`                                                 |
| The same columns on many tables                   | A base `dryv.Schema` class                                                                              |
| One field of another schema                       | `dryv.Field.project(Other.name)`                                                                        |
| A page or list envelope                           | A generic: `group.generic(...)` (see the Store example)                                                 |
| An enum                                           | `enum.StrEnum` registered with `dryv.Property.enum`                                                     |

If Dryv cannot express something, report it with the command and output. Do not imitate it with a helper or a placeholder.

## 4. Layout and naming

- One application entry point (`author.py`) that only composes groups and operations.
- A group per bounded area, with features inside it. Split files before they pass about 500 lines.
- Name values once, with limits (`shared.Email`), never bare strings.
- Operations are `PascalCase` verbs (`CreateProject`). Name input classes `…Input` so they never collide with operations.
- Comment what a part is for, with a short header per section.

## 5. Checking

Compiling is not enough: it accepts some contracts that generation rejects.

1. `dryv-py compile <entrypoint>`
2. `dryv generate --dry-run` — validates the Runtime IR, including every HTTP binding.
3. A type check (Pyright) and a formatter.

When restructuring, compile before and after and compare the two outputs. Only intended differences should remain.

## 6. Common mistakes

- Binding an input and expecting the wrong coverage. Whole-input binding and field binding are separate cases:
  - An input declared as one schema may bind the entire body once.
  - Named inline inputs bind each required field; a whole-input binding does not cover them (`ir.http.required_input_unbound`).
  - For a path and body split, bind the fields individually.
  - A whole binding that overlaps field bindings is rejected even when their physical destinations differ (`ir.facet.input_port_overlap`).
- Leaving a declared failure without an HTTP status.
- Declaring an operation but leaving it out of `.provides(...)`.
- Using a condition that is always true to stand in for a rule you have not written.
