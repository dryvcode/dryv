# Dryv Liquid Template Server

Standalone TypeScript/Bun implementation of the Dryv Template Server Protocol using LiquidJS.

The server is deliberately renderer-only. Dryv planning and Pack binding decide what should render, why it should render, which context it receives, and where generated output belongs. This implementation only turns an explicit Liquid template plus explicit JSON context and renderer configuration into text.

## Analysis and context

Analysed: exact requirements come from paths, `assign` aliases, loops and conditions, and read the same vocabulary as every analysed renderer. See `../_conformance/` for the shared proof.

## Boundary

```text
template + JSON context + configuration -> rendered text
```

The server does not interpret Canonical Runtime IR, select templates, choose artifact paths, inspect the Client workspace, or write generated files.

## Protocol

The server implements `dryv.templates/v1alpha1` with the same transport contract as the other Dryv Template Server implementations:

- `POST /sessions`
- `GET /ws`
- `session.attach`
- `session.close`
- `template.put`
- `render.file`
- streamed file lifecycle messages

Discovery is available at `GET /`.

## Liquid behavior

The renderer uses LiquidJS with JSON-only Dryv context. Common Liquid constructs such as variables, filters, conditionals, assignments, and loops work normally.

Supported renderer configuration:

```text
strictVariables  boolean, default false
strictFilters    boolean, default true
outputEscape     one of: none, escape, json; default none
```

Unknown configuration keys and invalid configuration values are rejected.

### Deterministic and portable restrictions

Dryv Template Servers must not gain ambient project authority. This implementation therefore creates LiquidJS with an empty in-memory template map. Liquid `include`, `render`, and `layout` lookups cannot read files from the server or Client filesystem. A future partial-template capability must be explicit and session-scoped through the Dryv Template Protocol.

Liquid date filters are disabled in this first version because Liquid accepts ambient values such as `now` and can otherwise depend on machine locale/timezone/current time. Packs should pass already-determined date/time values through explicit context instead.

Prototype-backed scope property access is disabled with LiquidJS `ownPropertyOnly`.

## Development

```bash
bun install
bun run check
```

Run the server:

```bash
bun run start
```

Default address:

```text
http://127.0.0.1:8768
```

## Architectural success criterion

Adding or using Liquid must not require Liquid-specific behavior in the Dryv Engine or API. The Engine selects and plans, the Template Server renders, and the Client applies generated output.
