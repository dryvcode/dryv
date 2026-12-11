# Coding and approval rules

Choose the owner before editing: Client, API, Engine, Author, Compiler or Template Server. Read its README and relevant tests. Canonical Runtime IR owns semantics; authors compile to it, packs consume projections, template servers render their syntax, and clients own workspace I/O and approved processes.

## Scope and evidence

Before edits, state the requested outcome and affected behavior, examples, tests and docs. Explicit approval covers that defined change set, including its specified mechanical moves and corrections. Ask again before widening scope, removing capabilities, changing contracts beyond authorization, deleting regression cases or weakening acceptance evidence.

When code and docs disagree, reproduce the discrepancy and preserve current evidence. Report whether the proposed resolution is a documentation correction, regression fix or behavior change. Never change an expected result just to make an unexpected failure pass, or relabel a failing supported feature as a proposal. Explain deleted assertions, changed snapshots and replacement evidence in the final review. CI cannot establish user consent.

## Contracts and imports

- Use named typed contracts after parsing; no unbounded dictionaries or records for known structures. Keep wire and constructor contracts aligned.
- Evolve `v1alpha1` in place. Do not add compatibility aliases, replacement contract families or migration layers without explicit approval. Database migration features are distinct from contract versioning.
- Python namespaces are `dryv.engine`, `dryv.api`, `dryv.author`, `dryv.compiler` and `dryv.templating.jinja`. Shared `dryv/__init__.py` and `dryv/templating/__init__.py` are forbidden.
- Same-directory imports are allowed. Parent-relative code imports are forbidden in code, tests, fixtures and emitted templates. Use configured aliases or package namespaces; preserve runtime resolution. Relative Markdown links remain allowed.
- Pydantic wire aliases use `validation_alias` and `serialization_alias` with name validation enabled when constructing by Python field name.

Use existing strict TypeScript, Ruff, mypy and Pyright settings. Fix diagnostics instead of disabling rules. Generation must be deterministic and explainable; do not infer semantics from framework names or hidden conventions.

## Repository boundaries

Keep the public starter CLI independent of Platform login, APIs, keys and services. External product instructions belong with that product. Do not introduce client-only settings into Engine contracts without an identified public semantic consumer.

Extend existing tooling. `scripts/` contains only four launchers; implementation belongs in `source/sdk/`. Do not add duplicate runners, speculative helpers, boilerplate docs or tests freezing folder counts. Read [example-specific rules](../../../examples/AGENTS.md) before pack or application work.

Update affected tests, examples and documentation in the same change. Use the [testing guide](testing.md) and [documentation impact review](../documentation/maintenance.md#review-changes).
