# Dryv API observability

The runnable Python API emits human-readable, colored console logs without changing Dryv semantic behavior.

## Normal mode

Run:

```bash
uv run dryv-api serve
```

Startup logs include:

- every mapped HTTP/WebSocket endpoint;
- the Dryv API HTTP URL and root discovery URL;
- every configured Template Server after a real connection has been established;
- each connected Template Server's name, version, HTTP URL, and WebSocket URL;
- the successful aiohttp server banner.

The default source-checkout configuration eagerly connects the Jinja and Handlebars Template Servers during API startup. A configured Template Server that cannot be reached or launched therefore fails early instead of first failing during generation.

Example startup shape:

```text
[Dryv] 73093 · 09/09 13:52:57  INFO    Bootstrap  API server endpoint
                                                  │  ├─ url       http://127.0.0.1:8750
                                                  │  └─ discovery http://127.0.0.1:8750/

[Dryv] 73093 · 09/09 13:52:57  INFO    Renderer   Connected 2 template servers
                                                  │  ├─ handlebars 0.1.0 · http://127.0.0.1:8766 · ws=ws://127.0.0.1:8766/...
                                                  │  └─ jinja      0.1.0 · http://127.0.0.1:8765 · ws=ws://127.0.0.1:8765/...
```

Runtime logs deliberately separate the primary event from secondary correlation metadata. The first line carries what happened; dim tree children carry request, session, build, record-count, digest, or error details.

Example request shape:

```text
[Dryv]  9351 · 09/09 08:03:41  INFO    HTTP       POST   /v1/prepare                                           200      2.9ms
                                                    │  └─ req      33e48d2b0521

[Dryv]  9351 · 09/09 08:03:41  INFO    Authoring  Canonical Runtime IR accepted
                                                    │  ├─ session  session-95418e40
                                                    │  ├─ build    build-0930e311
                                                    │  ├─ records  42
                                                    │  └─ digest   sha256:0123456789ab…
```

Normal mode intentionally shortens long session/build identifiers and digests. Full identities remain available in debug mode. HTTP logs use the canonical matched route, such as `/v1/authoring/{session_id}/{build_id}`, instead of repeating long concrete UUID paths; the actual identities appear underneath as metadata.

HTTP status and duration remain visually prominent:

- `2xx`/`3xx` status values use the success color;
- `4xx` values use warning emphasis;
- `5xx` values use error emphasis;
- requests at or above 250 ms gain duration emphasis;
- requests at or above 1 s use error-duration emphasis.

Typed Dryv API error code/message details are placed in a child `error` line rather than appended to the primary request line.

## Root discovery

`GET /` returns operational discovery metadata for the running API. In addition to Engine/API capabilities it includes:

- the observed API server URL;
- `template_servers`, containing only Template Servers currently connected by the API;
- each connected server's kind, name, version, protocol version, readiness, HTTP URL, WebSocket URL, session URL, and capabilities.

Local descriptor paths and launch commands are intentionally not exposed through the client-facing discovery endpoint.

## Debug mode

Enable verbose logs with either:

```bash
uv run dryv-api serve --debug
```

or:

```bash
DRYV_API_DEBUG=1 uv run dryv-api serve
```

Debug mode adds:

- incoming request lines before handling;
- matched route and peer information;
- full session/build identifiers and digests;
- query-string metadata where present;
- authoring WebSocket lifecycle details;
- per-artifact renderer requests;
- Template Server connection/cleanup details;
- full exception tracebacks for server-side failures.

Dryv deliberately does **not** dump request bodies in debug mode because project resources may contain application source, credentials, or other sensitive data.

## Colors

Colors are enabled automatically on interactive terminals. Primary messages receive stronger emphasis, subsystem labels have stable colors, and secondary tree metadata is dimmed so request noise does not compete with the event itself.

Set the standard `NO_COLOR` environment variable or pass:

```bash
uv run dryv-api serve --no-color
```

to disable ANSI output. The hierarchy remains readable without color.

## Port already in use

If another API process already owns the configured address, Dryv reports a concise bootstrap error instead of a Python traceback. Stop the existing process or select another port with `--port`.
