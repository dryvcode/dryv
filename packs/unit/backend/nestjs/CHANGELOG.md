# Changelog

## 0.3.3

- Import `AppModule` in the e2e test through the `#/` package import instead of a parent-relative path.

## 0.3.1

- Release the committed formatter action changes that make Prettier format staged files independently of Git ignore rules.

## 0.3.0

- Drop the pack's own `AppModule`; `main.ts` and the e2e test import the `AppModule` that `inject/backend/nestjs` generates through its `app` output slot.

## 0.1.0

- Initial composable NestJS backend project shell.
