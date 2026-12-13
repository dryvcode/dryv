# Server manifests

Normal projects configure client connections in `dryv.yaml`. Standalone server manifests remain infrastructure wiring for API deployments and Template Server development.

For a project, use:

```yaml
version: dryv/v1alpha1
workspace:
  path: dryv
servers:
  api: http://127.0.0.1:8750
  templates:
    jinja:
      url: http://127.0.0.1:8765
ignore:
  - "private-data/"
```

Only `servers.api` is needed for a custom API. Template entries are optional Client doctor and
developer tooling configuration. They do not mutate the Engine renderer registry. API URLs
contain no credentials. Explicit CLI/environment or editor settings override the project URL.
No fallback reads project `dryv.server.yaml` or `.dryvignore`; those files are left untouched.
Pack resource ignore rules and standalone server manifests retain their own behavior.

The source-checkout API default registry is `source/engine/python/api/dryv.server.yaml`.

## Shape

A server manifest describes how to reach each server. A `TEMPLATE_SERVER` entry declares exactly one of `runtime`, `command` or `url`:

```yaml
apiVersion: dryv.server/v1alpha1
servers:
  - kind: TEMPLATE_SERVER
    name: jinja
    runtime: python
    module: dryv.templating.jinja.cli.serve
  - kind: TEMPLATE_SERVER
    name: handlebars
    runtime: javascript
    entry: dist/bin/dryv-handlebars.js
  - kind: TEMPLATE_SERVER
    name: my-renderer
    command: [my-renderer, --stdio]
  - kind: TEMPLATE_SERVER
    name: shared-renderer
    url: https://templates.example.com
```

`TEMPLATE_SERVER.name` is the renderer name packs require. `DRYV_API_SERVER` entries only tell clients and tools where an API is, and take a `url`.

## Started by the API

With `runtime` or `command`, the API starts the server from the manifest directory and speaks to it over standard input and output. There is no port, and the process stops with the API.

- `runtime: javascript` runs `entry` with Node, Bun or Deno, whichever is on `PATH`. Set `DRYV_JAVASCRIPT_RUNTIME` to the path of one runtime to use it instead, for example when the API runs as a service that does not see a version manager.
- `runtime: python` runs `module` with the API's own interpreter first, then `python3` or `python`. `DRYV_PYTHON_RUNTIME` overrides it.
- `command` is for any other language and is run as written.

No runtime version is required up front: a runtime is used when the server it starts answers `info` with the supported protocol, and otherwise the next one is tried. Only absolute `PATH` entries are searched, so a project folder cannot supply the runtime. If none works, the error names the renderer and what was tried.

The messages are `REQ <id> <op> <bytes>` and `RES <id> <ok|err> <bytes>`, each followed by a body and a newline. `op` is `info`, `analysis` or `render`, and a body is JSON. Answers are matched by id. Byte counts are nonnegative decimals; invalid counts, incorrect terminators and incomplete frames fail the transport, while analysis and render failures are request errors so later requests continue. If the process exits, every pending request fails with an error naming the server, and the next request starts it again. `DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS` sets the request timeout.

## A server you run yourself

With `url`, the API connects over HTTP to a server that somebody else runs, so one renderer can be shared. It reads the discovery response at `url`, opens a session at the advertised `sessionUrl` and `websocketUrl`, and posts to `/analysis` and `/render`. The API never starts a command for a `url` entry. The renderers in this repository do not serve HTTP.

Renderer names come only from the registry, so a pack cannot make the API connect anywhere else. Each run's trace counts `work.renderer.<name>.<stdio|http>.analysis` and `.render`.

## Packs and Custom Renderers

Packs continue to declare renderer needs by name/capability in `dryv.pack.yaml`:

```yaml
plugins:
  - name: my-renderer
```

An advanced pack may include a server manifest beside the pack as optional runtime metadata, but it is not activated automatically. The project, CLI or API process must opt into that manifest explicitly.

This keeps rare custom plugin wiring possible without letting a pack silently make the engine call arbitrary URLs.

## Local and Remote Rules

A manifest is read by the API process: its `runtime`, `entry` and `command` refer to that machine, and a `url` must be reachable from it. The API discovery endpoint reports server identity and capabilities; `url`, `websocket_url` and `session_url` are null for a server the API started. Manifest paths and commands are not exposed.

## CLI resolution and doctor

Project commands resolve the API in this order:

```text
explicit --api / DRYV_API_URL
    ↓
project dryv.yaml servers.api
    ↓
normal default
```

The resolution source is preserved as `explicit`, `project` or `default` and is visible in CLI discovery/doctor machine evidence.

Ordinary generation uses the Template Servers already connected to the resolved API. Project `servers.templates` configuration does not mutate a running API's renderer registry per request.

`dryv server validate` checks project server settings without network access. `dryv server doctor` checks the resolved API plus every configured Template Server. With explicit `--launch`, an unreachable Template Server may be started from its project-declared command after the workspace trust boundary is satisfied. The CLI never launches a `DRYV_API_SERVER` from the manifest.
