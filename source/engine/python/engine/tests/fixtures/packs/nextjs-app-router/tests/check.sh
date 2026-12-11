#!/usr/bin/env bash
set -euo pipefail
test -f out/app/page.tsx
test -f out/app/users-view/page.tsx
test -f out/lib/operations.ts
grep -q -- '--content-primary' out/app/layout.tsx
grep -q '10201a' out/app/layout.tsx
grep -q '@media (prefers-color-scheme: dark)' out/app/layout.tsx
grep -q -- '--surface-background: "#10201a"' out/app/layout.tsx
grep -q 'data-collection="table"' out/app/users-view/page.tsx
grep -q 'data-flow="overlay"' out/app/users-view/page.tsx
bun install --silent --cwd out
bun run --cwd out typecheck
bun run --cwd out build
bun test client.test.ts
