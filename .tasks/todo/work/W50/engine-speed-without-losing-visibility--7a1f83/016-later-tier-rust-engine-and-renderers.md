---
{id: TSK-BDE9DF405A75,name: "Later tier: Rust engine and renderers",type: task,status: planned,priority: medium,created_at: 2026-12-08T15:11:31.130Z,updated_at: 2026-12-08T15:11:31.130Z,order: 16384}
---

# Later tier: Rust engine and renderers

## Goal

Record, and not start yet, the plan for a Rust Engine and native renderers, to begin only when contracts are stable and the Core tier wave is done. The aim is lower memory, fast startup and a single binary, while keeping generation deterministic and explainable.

## Context

The directory `source/engine/rust` exists but holds only a placeholder. Most of the speed gain available is already planned in the Core tier, so Rust should be judged against the numbers from the final baseline. The conformance fixtures from this wave are the acceptance test. Native renderers such as `minijinja` and Rust crates for Handlebars, Liquid and Mustache must each pass the Template Server conformance suite before use, since small behaviour differences matter. The wire protocol stays the same so the API and every client keep working.

## Acceptance checklist

- [ ] Generate Rust types from `source/schemas` so Python, TypeScript and Rust cannot drift.
- [ ] Port semantic loading and validation first, checked against the conformance fixtures.
- [ ] Port planning, then context projection, comparing plan bytes and context digests.
- [ ] Evaluate native renderers one at a time against the conformance suite.
- [ ] Expose the same wire protocol, and add a Rust file-apply core only if the Platform CLI needs it.
