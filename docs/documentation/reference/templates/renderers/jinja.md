# Dryv Jinja Plugin

The Jinja plugin is the first runnable implementation of Dryv's shared template-server contract.

It uses the shared typed contract shapes under `source/engine/python/engine/src/dryv/engine/contracts/generation/templates/`; it does not define a Jinja-specific competing contract.

## Analysis and context

Analysed: the server derives exact context requirements from a template snapshot, including `set` aliases, loops and includes. It reads the same context vocabulary as every analysed renderer; see [renderer conformance](../../../../../source/plugins/templating/_conformance/README.md) for the shared proof.

## Structure

`rendering/` owns Jinja analysis and execution, `server/stdio.py` the protocol over standard input and output, and `cli/serve.py` is the process entry point.

## Running

The API starts this server itself; there is no HTTP server to run.

```yaml
apiVersion: dryv.server/v1alpha1
servers:
  - kind: TEMPLATE_SERVER
    name: jinja
    runtime: python
    module: dryv.templating.jinja.cli.serve
```

`dryv-jinja` answers the same frames from a terminal. See [server manifests](../../engine/servers.md).

## Engine snapshot generation

The Engine asks for `analysis` and `render` with explicit supplied-resource snapshots. Analysis reports requested context paths; rendering uses the supplied closure and strict context rather than workspace files. Static includes are resolved only within that closure; unresolved or unsupported dynamic dependencies fail explicitly.

## Nested values

A one-argument macro may visit a field or loop item inside its argument. Analysis
requests the local subtree at the recursive call. The Engine follows each concrete
nested type and stops at declaration references. The analyzer rejects calls that
reuse the same value, capture an unrelated root or apply a dynamic transformation.

```jinja
{% macro describe(t) %}
  {{ t.kind }}
  {% if t.kind == 'array' %}{{ describe(t.items) }}{% endif %}
{% endmacro %}
```
