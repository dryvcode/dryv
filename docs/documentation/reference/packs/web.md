# Web pack: Zod schemas and a typed client

Handlebars only. Generates the browser side of an application:

| Output     | Content                                                                 |
| ---------- | ----------------------------------------------------------------------- |
| `schemas/` | One module per reusable property and schema: `XSchema` and the type `X` |
| `client/`  | One function per HTTP operation, plus `dryv-runtime.ts`                 |

Each folder has an `index.ts`.

## Activate it

A local pack source must be **inside the project** (the Engine rejects `..`). The runnable examples name `.packs`: `bun run example` copies `examples/packs/{backend,web}` there before each generation and lets the CLI see the git-ignored copy. In your own project, copy the pack folder into the project (and commit it).

```yaml
version: dryv/v1alpha1
sources:
  authoring:
    main: { type: python, path: contracts, entrypoint: author.py }
  packs:
    # Inside the project: `bun run example` copies examples/packs here.
    examples: { path: .packs }
authoring:
  source: { $ref: "#/sources/authoring/main" }
destinations:
  web: { path: _generated/web }
packs:
  web:
    source: { $ref: "#/sources/packs/examples", path: web }
    destination: { $ref: "#/destinations/web" }
```

Nothing else is needed for the actions: the pack declares them.

The contract must declare an application, because request paths are the full routes (application and
group HTTP roots plus the operation path).

## What the project needs

A `package.json` at the project root, and a `tsconfig.json` there with:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "strict": true,
    "allowImportingTsExtensions": true,
    "noEmit": true,
    "paths": { "#root/*": ["./*"] }
  },
  "include": ["_generated/web/**/*.ts", "web/**/*.ts"]
}
```

Generated files import each other as `#root/<project path>` (or through the destination's `imports`
alias, if you declare one), never through `../`. `bun build --target=browser` reads the same `paths`.

## Use it

```ts
import { createTodo } from "#root/_generated/web/client/index.ts";

const result = await createTodo(
  {
    baseUrl: "http://127.0.0.1:8001",
    headers: { Authorization: `Bearer ${token}` },
  },
  { title: "Write docs" },
);
if (result.ok) {
  result.data; // parsed with the Zod schema
} else if (result.error.kind === "failure") {
  result.error.failure; // a failure the contract declares for this operation
} else {
  result.error.status; // any other error status, such as 401 or 422
}
```

A response counts as a declared failure only when its status matches and its `detail.code` is the
failure's code, as the backend pack sends it. Anything else, such as a validation 422, is `"http"`.

(`createTodo` stands for whatever operations your contract declares.) `ClientOptions` is
`{ baseUrl, headers?, fetch? }`; `headers` may be an object or a function. Operations without input
take only the options. A successful response that does not match the contract throws
`ResponseShapeError`; network errors throw as `fetch` does.

## Wire names

JSON keys and request type properties are the field names **exactly as the contract authors them**
(`displayName` stays `displayName`, `display_name` stays `display_name`), which is what the backend
pack serialises. Path, query and header names are the ones the HTTP binding declares. A field bound to
the body on its own is sent as `{ "<field>": value }`.

## Actions

| Action      | Stage   | Does                                                                           |
| ----------- | ------- | ------------------------------------------------------------------------------ |
| `finalize`  | `files` | Writes safe doc comments and literal values; fails naming anything unsupported |
| `autofix`   | `files` | Biome, with its own configuration: removes unused imports                      |
| `format`    | `files` | Prettier                                                                       |
| `install`   | `final` | `bun add` of `zod`, and as dev packages `typescript`, `prettier`, Biome        |
| `typecheck` | `final` | `tsc --noEmit` with the project's `tsconfig.json`                              |

They need Bun, and network access the first time. Running them again changes nothing, and
`generate --check` reports no changes. With `--no-actions`, doc comments and literals are left as
markers, so the output does not compile.

## What is generated

- Objects are strict: unknown fields are rejected.
- Optional (may be absent) and nullable (may be `null`) are independent.
- Every pattern rule, format, length, range, `multiple_of`, integer width and decimal shape is
  checked. Length counts characters, not UTF-16 units.
- Enums, literals, durations, records, tuples, composites and generics keep their types.
- Schemas may refer to themselves.
- Invariants are checked. A rule that reads an absent or `null` field does not apply.
- Unknown and dynamic fields become `z.unknown()`, because the contract says so.

## Not supported

Generation fails and names the item for: unions; geometry; the `xml` format; temporal intervals,
year-month and month-day; temporal range, past, future and time zone rules; composite invariants;
invariants with no simple form (such as `not`); types nested deeper than a list or nullable value;
bounded lists inside a type; cookie, form and multipart inputs; non-JSON request bodies.

The CLI still writes the files when an action fails, and exits with an error. The written files
contain the marker, so they do not compile.

## Differences from the server

- The server (Pydantic) converts some types, for example the string `"5"` to a number. These schemas
  do not.
- `trim` uses JavaScript's definition of white space, which differs for U+0085 and U+FEFF.
- Regular expressions run in JavaScript; Python-only syntax fails when the module loads.
- Dates, times and durations are checked as ISO 8601 text by Zod, which accepts a narrower set of
  spellings than Pydantic.

## Test

```bash
bun source/sdk/checks/packs.ts web
```

Needs a running Engine. It generates `tests/fixture`, type checks it, tests the schemas, tests the
client against a stub server, bundles for the browser, and checks that actions repeat cleanly, output
is deterministic and unsupported input fails by name. It also generates this pack from the backend
fixture's contract and runs the accept and reject cases in `examples/packs/cases.json`, which the
backend pack runs against Pydantic. The client is tested against a generated backend by `bun run example todo test`.
