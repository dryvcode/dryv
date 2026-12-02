#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${DRYV_MONGODB_TEST_URL:?Set an owned disposable replica-set URL}"
proof_root="$(git rev-parse --show-toplevel)"
bun install --frozen-lockfile
bunx tsc -p tsconfig.source.json
bunx prettier --check './*.ts' '../templates/{runtime}/*.ts'
export PYTHONPATH="$proof_root/source/engine/python/engine/src"
"$proof_root/source/engine/python/engine/.venv/bin/python" prepare.py
bunx tsc -p tsconfig.json
bun test runtime.test.ts
