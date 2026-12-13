# Dryv Mustache Template Server

Standalone TypeScript/Bun implementation of the Dryv Template Server Protocol using Mustache.js.

This plugin is intentionally logic-light. Its purpose is both practical rendering and an architectural pressure test: Dryv planning and pack binding should prepare enough explicit context that templates do not become mini compilers.

## Analysis and context

Mustache looks a name up through every enclosing section and cannot say which level it means, so:

- outside a section, a name is read from the context root, and must start with one (`schema`, `file`, `pack` and so on);
- a section asks for everything below its path;
- inside a section, a name that starts with a context root is read from the root, and any other name from the section's item.

Because a section takes its whole subtree, Mustache templates ask for more context than the same template in the other renderers. A name that is not in the context fails the render. Partials are resolved only within the supplied snapshot. Lambdas cannot cross the protocol, and no configuration keys are accepted.

Values are HTML-escaped by `{{name}}` unless the pack turns escaping off; `{{{name}}}` never escapes.

## Running

The API starts this server itself and speaks to it over standard input and output; there is no HTTP server to run. Its manifest asks for any JavaScript runtime:

```yaml
runtime: javascript
entry: dist/bin/dryv-mustache.js
```

See [server manifests](../../engine/servers.md) for how a runtime is chosen. `bun run build` emits `dist/`, and `bun run bundle` writes one file with its libraries inside for shipping.
