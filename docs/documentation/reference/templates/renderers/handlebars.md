# Dryv Handlebars Template Server

`@dryvcode/handlebars` is a TypeScript implementation of the shared Dryv template-server protocol using Handlebars.

It is a renderer capability only. It does not interpret Runtime IR, select templates, choose output paths, inspect user projects, or write generated files.

## Analysis and context

Analysed: exact requirements come from paths, `each`/`with` block parameters, `if`/`unless`, `lookup` and static partials. Only the built-in block helpers exist, so branches read derived context such as `value.is.*` and `has_*`, and literals use `*_json` fields. See [renderer conformance](../../../../../source/plugins/templating/_conformance/README.md) for the shared proof.

## Running

The API starts this server itself and speaks to it over standard input and output; there is no HTTP server to run. Its manifest asks for any JavaScript runtime:

```yaml
runtime: javascript
entry: dist/bin/dryv-handlebars.js
```

See [server manifests](../../engine/servers.md) for how a runtime is chosen. `bun run build` emits `dist/`, and `bun run bundle` writes one file with its libraries inside for shipping.

## Structure

`src/protocol/` holds the `dryv.templates/v1alpha1` contract types and parsers, `src/rendering/` analysis and rendering, and `src/server/transport/` the standard input and output protocol.

## Engine snapshot generation

The Engine asks for `analysis` and `render` with explicit supplied-resource snapshots. Analysis reports requested context paths; rendering uses the supplied closure and strict context rather than workspace files. Static partials are resolved only within that closure; unresolved or unsupported dynamic dependencies fail explicitly. Prototype property and method access stays disabled, and project helper code is not loaded.
