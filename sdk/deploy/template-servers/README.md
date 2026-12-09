# Dryv Template Server images

This directory builds one internal-only container image for each maintained Template Server. Each image runs as the unprivileged `dryv` user, listens on all container interfaces, and reports health from its protocol discovery endpoint at `GET /`.

Build from the repository root so the locked workspace dependencies and the local Python engine/API packages are available:

```bash
docker build -f sdk/deploy/template-servers/jinja/Dockerfile -t dryv-jinja:local .
docker build -f sdk/deploy/template-servers/handlebars/Dockerfile -t dryv-handlebars:local .
docker build -f sdk/deploy/template-servers/liquid/Dockerfile -t dryv-liquid:local .
docker build -f sdk/deploy/template-servers/mustache/Dockerfile -t dryv-mustache:local .
```

The images expose their internal listening ports as follows:

| Server     | Port | Image                   |
| ---------- | ---: | ----------------------- |
| Jinja      | 8765 | `dryv-jinja:local`      |
| Handlebars | 8766 | `dryv-handlebars:local` |
| Mustache   | 8767 | `dryv-mustache:local`   |
| Liquid     | 8768 | `dryv-liquid:local`     |

Each image accepts the server's `serve --host --port` arguments after the image name to override its defaults. The images contain only the server executable and runtime needed to serve; they do not decide pack selection, interpret Runtime IR, or write generated project files. Mustache supports rendering only; it does not provide template analysis and must not be selected for analysed generation.

Run one locally and inspect its health status:

```bash
docker run --rm -d --name dryv-jinja -p 127.0.0.1:8765:8765 dryv-jinja:local
docker inspect --format '{{.State.Health.Status}}' dryv-jinja
docker rm -f dryv-jinja
```

## Local API stack

`compose.yml` builds the API image and all four Template Server images. The API receives URL-only descriptors for the servers; its wrapper reads `DRYV_TEMPLATE_SERVER_*_URL` environment variables and does not launch server processes. Template Server ports stay on the Compose network. Only the API is published to the host, bound to loopback by default.

Start the stack from the repository root:

```bash
docker compose -f sdk/deploy/template-servers/compose.yml \
  --env-file sdk/deploy/template-servers/.env.example up --build -d
docker compose -f sdk/deploy/template-servers/compose.yml \
  --env-file sdk/deploy/template-servers/.env.example ps
```

The API is available at `http://127.0.0.1:8750` by default. Generate from the quickstart example with:

```bash
DRYV_API_URL=http://127.0.0.1:8750 \
  dryv generate \
    --root source/engine/python/engine/tests/fixtures/projects/quickstart --yes
```

Stop the stack with:

```bash
docker compose -f sdk/deploy/template-servers/compose.yml \
  --env-file sdk/deploy/template-servers/.env.example down --remove-orphans
```

The build targets use pinned Bun, Node.js, Python and uv version tags; TypeScript dependencies come from the repository's `bun.lock`, and Jinja dependencies come from its `uv.lock`. These local image definitions do not configure a public registry or publish images. The API-to-server Compose wiring and public deployment are tracked separately.
