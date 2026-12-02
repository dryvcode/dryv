# syntax=docker/dockerfile:1.7
ARG BUN_VERSION=1.4.2
ARG NODE_VERSION=24.18.0
FROM oven/bun:${BUN_VERSION}-slim AS build
WORKDIR /repo
COPY . .
RUN mkdir -p /out \
 && bun install --filter @dryvcode/handlebars --frozen-lockfile --production --ignore-scripts \
 && bun build --compile ./source/plugins/templating/handlebars/bin/dryv-handlebars.ts \
      --outfile /out/dryv-handlebars

FROM node:${NODE_VERSION}-slim
LABEL org.opencontainers.image.title="Dryv Handlebars Template Server" \
      org.opencontainers.image.description="Renderer-only Dryv Handlebars Template Server" \
      org.opencontainers.image.source="https://github.com/dryvcode/dryv" \
      org.opencontainers.image.licenses="Apache-2.0"
COPY --from=build /out/dryv-handlebars /usr/local/bin/dryv-handlebars
RUN useradd --system --create-home --uid 10001 dryv
USER dryv
EXPOSE 8766
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:8766/').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"
ENTRYPOINT ["/usr/local/bin/dryv-handlebars", "serve", "--host", "0.0.0.0", "--port", "8766"]
