#!/usr/bin/env bash
# Typecheck the generated DTOs against class-validator, then validate real samples.
set -euo pipefail
bun install --silent
bunx tsc -p tsconfig.json
bun test dtos.test.ts
# Prove default output works without Swagger; install the optional dependency only afterward.
bun add --no-save --silent @nestjs/common@^11 @nestjs/swagger@^11 rxjs@^7
bunx tsc -p tsconfig.swagger.json
bun test swagger.test.ts
