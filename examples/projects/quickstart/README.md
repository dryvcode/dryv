# Python quickstart

Read [contracts/author.py](contracts/author.py): a reusable constrained name, a User schema, a feature-owned CreateUser operation, an explicit POST body/201 response mapping and an application that provides it. Contracts do not implement handlers, authorize requests or persist users.

From the repository root, after `bun run setup`:

```bash
python3 examples/projects/quickstart/prepare.py /tmp/dryv-quickstart
git -C /tmp/dryv-quickstart init -q
git -C /tmp/dryv-quickstart add -A
bun run dryvx trust --root /tmp/dryv-quickstart --yes
bun run dryvx generate --root /tmp/dryv-quickstart --yes
```

Start the Engine and template servers with `bun run dev` for generation. Preparation needs the repository's Python author/compiler environment; it validates and captures the authored contracts twice, then copies IR and the three shared packs to the scratch directory. Validate and plan the prepared project with the starter CLI:

```bash
bun run dryvx validate --root /tmp/dryv-quickstart
bun run dryvx plan --root /tmp/dryv-quickstart
```

FastAPI emits Python models and a router/service contract under `generated/python`; Zod emits TypeScript validation schemas under `generated/typescript`. Supply application services and runtime dependencies to run generated endpoints. No database or PostgreSQL migration is activated in this introductory project.

Run `bun source/sdk/checks/examples.ts quickstart --verify-generated` to check typing, subprocess compilation and deterministic isolated generation.
