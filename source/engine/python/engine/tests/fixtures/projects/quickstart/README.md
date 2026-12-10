# Quickstart project

The smallest project the Engine accepts: one Runtime IR file (`dryv.ir.yaml`), one local pack
(`packs/validation`) that plans one text file per schema, rendered by the Jinja template server, and the
`dryv.yaml` that wires them together.

Start the Engine with `bun run dev`, then validate and plan with the repository's starter CLI:

```bash
bun run dryvx trust --root source/engine/python/engine/tests/fixtures/projects/quickstart --yes
bun run dryvx validate --root source/engine/python/engine/tests/fixtures/projects/quickstart
bun run dryvx plan --root source/engine/python/engine/tests/fixtures/projects/quickstart
```

The pack plans `generated/user.txt` and `generated/account.txt`. Validation and planning do not write generated files.
