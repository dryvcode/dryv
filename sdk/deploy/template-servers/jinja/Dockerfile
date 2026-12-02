# syntax=docker/dockerfile:1.7
ARG PYTHON_VERSION=3.12.14
FROM python:${PYTHON_VERSION}-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.8.22 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/dryv
WORKDIR /src
COPY source/engine/python/engine source/engine/python/engine
COPY source/engine/python/api source/engine/python/api
COPY source/plugins/templating/jinja source/plugins/templating/jinja
RUN uv sync --project source/plugins/templating/jinja --frozen --no-dev --no-editable

FROM python:${PYTHON_VERSION}-slim
LABEL org.opencontainers.image.title="Dryv Jinja Template Server" \
      org.opencontainers.image.description="Renderer-only Dryv Jinja Template Server" \
      org.opencontainers.image.source="https://github.com/dryvcode/dryv" \
      org.opencontainers.image.licenses="Apache-2.0"
COPY --from=build /opt/dryv /opt/dryv
RUN useradd --system --create-home --uid 10001 dryv
USER dryv
ENV PATH=/opt/dryv/bin:$PATH PYTHONUNBUFFERED=1
EXPOSE 8765
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/', timeout=4)"
ENTRYPOINT ["dryv-jinja", "serve", "--host", "0.0.0.0", "--port", "8765"]
