# Test packs and their generated output

Run the maintained fixtures from the repository root after `bun run setup`:

```bash
bun source/sdk/checks/packs.ts backend
bun source/sdk/checks/packs.ts web
bun run check:examples
```

The pack runner creates a temporary project, copies the pack fixture and pack resources, generates with the starter CLI, runs `tests/check.sh` and checks the fixture's handwritten types. A missing default local Engine can be started automatically; an explicitly configured unavailable `DRYV_API_URL` fails instead of selecting another server.

`bun source/sdk/checks/packs.ts --keep backend` retains generated output for inspection. Never copy generated files into the maintained templates as a fix.

## What each layer proves

Backend's fixture serves generated routes, validates Pydantic models and applies SQLite output. Web's fixture checks Zod schemas and fetch-client behavior, browser bundling and generation failures. Both use [the shared validation cases](../../../../examples/packs/cases.json) against the same authored fixture. These cover a bounded set of accept/reject cases, not universal equivalence: coercion, regular expressions, whitespace and date spellings differ between runtimes.

The examples check generates two fresh copies, compares bytes, regenerates without changes, compares local output when present, runs strict Python/TypeScript checks and pytest, then requests the running application's `/` and `/docs`. It rejects tracked generated/runtime output. Todo's tests also exercise the generated client against a server. HTTP smoke checks do not prove all interactive browser behavior.

## Update meaningful evidence

For a bug fix, retain a reproducer that fails for the original behavior and asserts the corrected result. For rejection behavior, assert the relevant unsupported item or diagnostic rather than merely a nonzero process exit. Preserve independent expected results when moving fixtures.

Changes to supported behavior, baseline expectations or coverage need scoped user approval before implementation unless already explicitly authorized. Do not regenerate snapshots or remove an inconvenient case merely to make a check pass. Contract/Engine gaps discovered while working on examples are separate changes under [the example rules](../../../../examples/AGENTS.md).

For affected templates, run the pack fixture and example using them. For shared Engine/context/renderer changes, also run their owning suites. Run `bun run check:docs` after changing documentation. Describe what was executed, skipped or blocked; a link to a test is not a claim it passed on the current commit.
