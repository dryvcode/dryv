#!/usr/bin/env bash
# Runs inside the generated fixture project.
set -euo pipefail
WEB_PACK_TESTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export WEB_PACK_TESTS

bun install --silent
bunx tsc --noEmit
bun test web.test.ts
bun build ./browser.ts --target=browser --outdir=dist >/dev/null
bun "$WEB_PACK_TESTS/generation.ts" "$PWD"
bun "$WEB_PACK_TESTS/cases.ts" "$PWD"
