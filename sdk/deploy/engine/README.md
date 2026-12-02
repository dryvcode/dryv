# Dryv Engine

The Dryv Engine turns a Dryv project into generated code. It bundles the engine, its HTTP API and the Jinja and Handlebars template servers. Clients such as the `dryv` CLI and the VS Code extension talk to it over the API.

There is no public hosted Engine and no Engine token. The Engine runs locally on your machine, with no login, or inside your Playground on the Dryv Platform, reached through the Platform API. Login is only needed for Platform features (sync, publishing, private packs); see https://docs.dryvcode.com.

## Run

```bash
docker run --rm -p 8750:8750 ghcr.io/dryvcode/dryv-engine:main
```

Then point a client at it:

```bash
DRYV_API_URL=http://127.0.0.1:8750 dryv generate
```

## Build from source

```bash
docker build -f sdk/deploy/engine/Dockerfile -t dryv-engine .
```
