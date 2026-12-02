#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${DRYV_EXECUTION_TEST_URL:?Set a dedicated disposable PostgreSQL URL}"
: "${DRYV_REDIS_TEST_URL:?Set a dedicated disposable Redis URL}"
execution_root="$(git rev-parse --show-toplevel)"
bun install --frozen-lockfile
bunx tsc -p tsconfig.source.json
bunx prettier --check './*.ts' '../templates/runtime/*.ts'
export PYTHONPATH="$execution_root/source/engine/python/engine/src:$execution_root/source/engine/python/api/src:$execution_root/source/plugins/templating/jinja/src"
"$execution_root/source/plugins/templating/jinja/.venv/bin/python" prepare.py .dryv
bunx tsc -p tsconfig.json
bun test execution.test.ts
