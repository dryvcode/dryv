# Agent rules for `examples/`

These add to the root [AGENTS.md](../AGENTS.md). They apply to people too.

## Do

- Generate only through the starter CLI (`bun run dryvx`) or the root example commands, so output is reproducible.
- Fix wrong output in the template or the contract, then regenerate. The output is never the source.
- Comment every statement in `contracts/`: examples teach, so a reader must learn what each line means and causes.
- Make generated code readable: a header naming its source, docstrings from authored descriptions, short section comments.
- Keep handwritten code in `app/` and `web/`, so it is obvious what Dryv wrote and what a person wrote.
- Run `bun run check:examples` before saying work is done.

## Don't

- Don't edit or commit anything under `_generated/` or `data/`. A check fails if either is tracked.
- Don't add an example or a pack without maintainer approval. Two of each is the point.
- Don't change `source/engine`, `source/plugins`, `.github/` or contract versions as part of example work. Report the gap instead.
- Don't delete or weaken a test to make it pass.
- Don't emit `Any` or `z.unknown()` for a feature a pack does not support. Fail generation and name the field.
- Don't present a declared policy or workflow as enforced when no code enforces it.
- Don't use parent-relative imports, including in emitted code.
