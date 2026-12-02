# Dryv Mustache Template Server

Standalone TypeScript/Bun implementation of the Dryv Template Server Protocol using Mustache.js.

This plugin is intentionally logic-light. Its purpose is both practical rendering and an architectural pressure test: Dryv planning and pack binding should prepare enough explicit context that templates do not become mini compilers.

## Analysis status

Render-only. Mustache sections don't say whether a key is a boolean, an object or a list, so the server can't derive exact requirements without extra cardinality knowledge. It renders supplied context but is not part of analysed generation, and no protocol change is planned for it.

## Boundary

The server knows only:

```text
template + JSON context + configuration -> rendered text
```

It does not know Dryv Runtime IR concepts such as Schema, Operation, View, Part, Exposure, or Storage, and it does not select templates or output paths.

## Protocol

The server implements `dryv.templates/v1alpha1` with the same transport contract as the other Dryv template servers:

- `POST /sessions`
- `GET /ws`
- `session.attach`
- `session.close`
- `template.put`
- `render.file`
- streamed file lifecycle messages

Discovery is available at `GET /`.

## Mustache behavior

Supported directly by Mustache.js:

- escaped variables: `{{name}}`
- unescaped variables: `{{{name}}}`
- sections: `{{#items}}...{{/items}}`
- inverted sections: `{{^items}}...{{/items}}`
- nested JSON context

Dryv render context is JSON-only, so Mustache lambdas/functions cannot cross the protocol boundary.

Renderer-specific configuration is deliberately empty in this first version. Unknown configuration keys are rejected. Partials are not supplied implicitly from the filesystem; if partial support is added later it must remain explicit and session-scoped.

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
http://127.0.0.1:8767
```

## Architectural success criterion

Adding or using this server should not require Mustache-specific behavior in the Dryv Engine or API. The planner/pack determines what and why to render; this server only renders the explicit template and context it receives.
