---
{
  id: DOC-REFERENCE-GENERAL-SERVERS,
  name: "Server manifests",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-10-05,
      code:
        [
          source/engine/python/api/src/dryv/api/contracts/plugins/templates/server.py,
          source/engine/python/api/src/dryv/api/plugins/templates,
          source/apps/cli/src/workspace/server.ts,
          source/apps/cli/src/workspace/template-server.ts,
        ],
    },
}
---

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
      command: [dryv-jinja, serve]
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

A server manifest describes one or more runtime endpoints:

```yaml
apiVersion: dryv.server/v1alpha1
servers:
  - kind: TEMPLATE_SERVER
    name: jinja
    url: http://127.0.0.1:8765
    command:
      - dryv-jinja
      - serve
  - kind: DRYV_API_SERVER
    name: local
    url: http://127.0.0.1:8750
```

`TEMPLATE_SERVER.name` is the renderer name packs require. The API connects to `url` and reads the server's live discovery response before rendering when that manifest is supplied to the API process as runtime configuration. If the URL is unavailable and `command` is present, the local API may launch the command from the manifest directory and retry discovery.

The API template renderer uses only `TEMPLATE_SERVER` entries. `command` is valid only for `TEMPLATE_SERVER`; API endpoints remain observational connection targets. `DRYV_API_SERVER` entries are for clients and tools that need to discover an API endpoint.

## Transports

A Template Server is reached over HTTP by default: the API connects to `url`, reads the discovery response and posts analysis and render requests.

A `TEMPLATE_SERVER` entry may also declare `stdio_command`, a command that serves the same analysis and render requests over its standard input and output. With `DRYV_TEMPLATE_TRANSPORT=stdio` the API starts that command itself and keeps it for the run, so there is no port and no discovery race. A server without `stdio_command` (for example Mustache) stays on HTTP. Any other value of `DRYV_TEMPLATE_TRANSPORT`, or none, means HTTP. A `url` that is not on this machine (not `127.0.0.1`, `localhost` or `::1`) is always HTTP, because a remote API cannot start a local command. Renderer names come only from the registry, so a pack cannot make the API connect anywhere else.

The messages are `REQ <id> <op> <bytes>` and `RES <id> <ok|err> <bytes>`, each followed by a body and a newline. `op` is `info`, `analysis` or `render`, and a body is the JSON the HTTP endpoints take and return. Answers are matched by id. If the server process exits, every pending request fails with an error naming the server, and the next request starts the server again. The request timeout (`DRYV_TEMPLATE_SERVER_TIMEOUT_SECONDS`) applies to both transports.

Each run's trace carries `work.renderer.<name>.<transport>.analysis` and `.render` counts, so the transport used per renderer is visible in the evidence. Both transports share one set of handlers in each server, so the answers are identical. On a large project the stdio run took the same time as HTTP, so HTTP stays the default.

## Packs and Custom Renderers

Packs continue to declare renderer needs by name/capability in `dryv.pack.yaml`:

```yaml
requires:
  - name: my-renderer
```

An advanced pack may include a server manifest beside the pack as optional runtime metadata, but it is not activated automatically. The project, CLI or API process must opt into that manifest explicitly.

This keeps rare custom plugin wiring possible without letting a pack silently make the engine call arbitrary URLs.

## Local and Remote Rules

Local template plugins work when the Dryv API process can reach their `url` or launch their `command`.

Remote APIs can only use URLs reachable from the remote API environment. A local `command` in a manifest sent to a remote API is not useful unless that remote API process has the same command and working directory available.

The client-facing API discovery endpoint exposes live server identity, URLs and capabilities. It does not expose manifest paths or launch commands.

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
