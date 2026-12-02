# syntax=docker/dockerfile:1.7
#
# The Dryv API image: the API, the engine it wraps, and the Jinja and Handlebars
# template servers the API launches as child processes. Clients talk only to the API.
#
#   docker build -f sdk/deploy/engine/Dockerfile -t dryv-engine .
#   docker run --rm -p 8750:8750 dryv-engine
#
# Build context: the repository root.

ARG PYTHON_VERSION=3.12
ARG BUN_VERSION=1.4.2

FROM oven/bun:${BUN_VERSION}-slim AS bun

# -- Python: engine + API + Jinja server in one virtual environment ---------------------
FROM python:${PYTHON_VERSION}-slim AS python-build
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /src
COPY source/engine/python/engine source/engine/python/engine
COPY source/engine/python/api source/engine/python/api
COPY source/plugins/templating/jinja source/plugins/templating/jinja
RUN uv venv /opt/dryv \
 && uv pip install --no-sources --python /opt/dryv/bin/python \
      ./source/engine/python/engine ./source/engine/python/api ./source/plugins/templating/jinja

# -- Handlebars server: its sources and production dependencies --------------------------
FROM bun AS handlebars-build
WORKDIR /repo
COPY package.json bun.lock ./
COPY source/plugins/templating/handlebars/package.json source/plugins/templating/handlebars/package.json
RUN bun install --filter @dryvcode/handlebars --frozen-lockfile --production --ignore-scripts
WORKDIR /repo/source/plugins/templating/handlebars
COPY source/plugins/templating/handlebars/bin ./bin
COPY source/plugins/templating/handlebars/src ./src

# -- Runtime -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim
LABEL org.opencontainers.image.title="Dryv Engine" \
      org.opencontainers.image.description="Dryv Engine: turns Dryv projects into generated code. Clients reach it through its HTTP API. Run: docker run -p 8750:8750 ghcr.io/dryvcode/dryv-engine" \
      org.opencontainers.image.source="https://github.com/dryvcode/dryv" \
      org.opencontainers.image.licenses="Apache-2.0"

COPY --from=bun /usr/local/bin/bun /usr/local/bin/bun
COPY --from=python-build /opt/dryv /opt/dryv
COPY --from=handlebars-build /repo/node_modules /repo/node_modules
COPY --from=handlebars-build /repo/source/plugins/templating/handlebars /repo/source/plugins/templating/handlebars
COPY sdk/deploy/engine/servers /opt/dryv-servers

RUN useradd --system --create-home --uid 10001 dryv
USER dryv
ENV PATH=/opt/dryv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    DRYV_API_MAX_REQUEST_SIZE_MB=64

EXPOSE 8750
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8750/health', timeout=4)"

ENTRYPOINT ["dryv-api", "serve", "--host", "0.0.0.0", "--port", "8750", "--no-color", \
            "--template-server", "/opt/dryv-servers/jinja/dryv.server.yaml", \
            "--template-server", "/opt/dryv-servers/handlebars/dryv.server.yaml"]
