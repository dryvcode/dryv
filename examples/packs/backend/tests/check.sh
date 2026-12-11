#!/usr/bin/env bash
# Run inside the rendered fixture project by source/sdk/checks/packs.ts.
set -euo pipefail
tests="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$tests/../../../.." && pwd)"
export DRYV_CASES="$tests/../../cases.json"
export DRYV_API_URL="${DRYV_API_URL:-http://127.0.0.1:8750}"
project="$PWD"

uv sync --quiet
uv run --quiet pytest -q
bash "$tests/generation.sh" "$repo" "$project"
