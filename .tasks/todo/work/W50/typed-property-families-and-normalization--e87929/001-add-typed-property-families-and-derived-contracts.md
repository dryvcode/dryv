---
{id: TSK-A405D13AA719,name: Add typed property families and derived contracts,type: task,status: completed,priority: medium,created_at: 2026-12-09T03:08:07.517Z,updated_at: 2026-12-09T03:23:16.329Z,order: 1024,extra: {status_history: [{from: planned,to: in-progress,at: 2026-12-09T03:08:11.982Z},{from: in-progress,to: completed,at: 2026-12-09T03:23:16.329Z}],tracking: {segments: [{base_ref: refs/tracking/TSK-A405D13AA719/1796785691984-start,started_at: 2026-12-09T03:08:12.458Z,end_ref: refs/tracking/TSK-A405D13AA719/1796786596334-end,ended_at: 2026-12-09T03:23:16.330Z,summary: {files: 37,insertions: 1254,deletions: 237}}]}}}
---

# Typed property families and derived contracts

## Goal

Make reusable value contracts readable through typed Python property classes with one base contract and independently named derived alternatives. Prove that these declarations compile through the real subprocess and preserve their complete meaning for Engine validation and pack context consumption.

## Context

The approved design uses explicit registration names, `base`, and immutable `derive()` builders. Dotted variant identities such as shared.Name.allowEmpty are intentional. A derived length minimum replaces that bound while retaining the maximum and explicit normalization. Optionality, nullability and collection usage remain field concerns. Trimming is declarative metadata only: authoring defines it, compilation preserves it, the Engine validates its structure and exposes it, and packs own runtime enforcement. Existing union Variant contracts remain unchanged. Work stays on develop without commits, pushes, pack rewrites or changes to Sourceit's active contracts. Existing direct property registration remains supported. Snapshot state remains typed and reference decoding remains restricted to supported contracts.

## Acceptance checklist

- [x] Implement typed family decorators, immutable derivation and explicit bound clearing with ownership and identity diagnostics.
- [x] Carry explicit text trimming through author capture, compiler, v1alpha1 Engine contracts and generation contexts.
- [x] Add readable examples, positive and invalid typing consumers and subprocess/Engine regression evidence.
- [x] Run affected tests, import and Python type checks, documentation validation and bun run check; record unrelated failures.
- [x] Document exact defaults, Unicode whitespace semantics and pack responsibilities; present reviewable examples without changing Sourceit.

## Comments

### 2026-12-09T03:20:35.876Z · Alidantech

Implemented family decorators, immutable derived string/numeric/temporal/enum builders and explicit bound/pattern clearing. Real subprocess family declarations match independently authored properties and semantic digests. Added v1alpha1 text normalization metadata and bounded Engine pack-context projection without executing validators. Sourceit and packs remain unchanged. Final proof and repository checks are running.

### 2026-12-09T03:23:16.211Z · Alidantech

Completed acceptance: bun run check exits 0; proof positive mypy/Pyright checks pass and both reject all 226 marked-invalid lines; 789 proof tests pass. All 47 example roots compile through the actual author interpreter and prior document digests are unchanged. Author 130 tests, full compiler/Engine suites, independent semantic digest comparisons and complete example Engine validation pass. Imports, all component Python typechecks, docs (128 pages), Ruff and git diff checks pass. A final strict-boolean normalization regression rejects numeric 1; focused Engine tests and Engine mypy/Pyright pass after that refinement. Existing 31 TypeScript lint warnings and two opt-in Engine skips remain. Sourceit/packs unchanged; no commits or pushes.
