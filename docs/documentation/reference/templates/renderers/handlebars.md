# Dryv Handlebars Template Server

`@dryvcode/handlebars` is a TypeScript implementation of the shared Dryv template-server protocol using Handlebars.

It is a renderer capability only. It does not interpret Runtime IR, select templates, choose output paths, inspect user projects, or write generated files.

## Analysis and context

Analysed: exact requirements come from paths, `each`/`with` block parameters, `if`/`unless`, `lookup` and static partials. Only the built-in block helpers exist, so branches read derived context such as `value.is.*` and `has_*`, and literals use `*_json` fields. See [renderer conformance](../../../../../source/plugins/templating/_conformance/README.md) for the shared proof.

## Runtime

- Bun 1.3.14+
- TypeScript 7.0+
- Handlebars 4.7.9
- Fastify 5.12+
- `@fastify/websocket` 11.3+

The repository keeps TypeScript source only. Bun executes the TypeScript source directly for development, while `bun run build` emits `dist/` for package installation. Generated JavaScript stays out of version control.

## Structure

```text
plugins/templating/handlebars/
├── bin/
│   └── dryv-handlebars.ts
├── src/
│   ├── protocol/
│   ├── rendering/
│   └── server/
│       ├── sessions/
│       └── transport/
├── tests/
├── dryv.server.yaml
├── package.json
└── tsconfig.json
```

`protocol/` is the TypeScript binding for the existing `dryv.templates/v1alpha1` wire contract. Raw JSON is accepted only by its parsers. Known messages become discriminated TypeScript contracts before server logic sees them.

## Run

```text
bun install
bun run check
bun run start
```

Or after installing the package:

```text
dryv-handlebars serve
```

The installed executable uses Bun through its shebang. The default server address is `127.0.0.1:8766`. `--host` and `--port` can override it.

## Engine snapshot generation

The Engine generation adapter uses `POST /analysis` and `POST /render` with explicit supplied-resource snapshots. Analysis reports requested context paths; rendering uses the supplied closure and strict context rather than workspace files. Static includes/partials are resolved only within that supplied closure; unresolved or unsupported dynamic dependencies fail explicitly.

The owning renderer analysis tests cover this path. Direct session-based rendering remains available separately; its lifecycle below is not the Engine generation port.

## Protocol

```text
GET /
  ↓
POST /sessions
  ↓
WebSocket /ws
  ↓
session.attach
  ↓
template.put
  ↓
render.file
  ↓
file.started
file.chunk
file.completed | file.failed
  ↓
session.close
```

Templates are retained only inside the explicit session and are destroyed when the session closes.

Handlebars produces a complete rendered string synchronously, so each successful `render.file` currently emits one `file.chunk`. This keeps the shared Dryv streaming lifecycle without pretending Handlebars has native incremental rendering.

## Renderer configuration

The per-file `configuration` object supports only explicit Handlebars compile options:

- `noEscape`
- `strict`
- `assumeObjects`
- `preventIndent`
- `ignoreStandalone`
- `explicitPartialContext`

All are booleans. Unknown configuration fields fail the render.

Snapshot rendering registers only explicitly supplied static partials and versioned built-in helpers. Prototype property and method access remains disabled; arbitrary project helper code is not loaded.
