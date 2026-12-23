# Applications, stores and evolution

Applications compose canonical groups, policies, surfaces and scope facets. Usage activates a particular canonical application and its participating packs; it does not invent another semantic application. Independent authored roots remain independent.

The runnable [Store](../../../../examples/store/README.md) declares `shop` and `office` in Python and selects them in Usage. Shared models do not imply shared operation visibility. See [coordinated applications](../../guides/applications/composition.md) for the current runnable path.

## Stores and persistence

Canonical stores express persistence identity and associations. Usage store connections supply target/environment configuration, never credential values. A Client supplies environment facts and any approved database operations; the Engine plans from typed data. The Backend example generates SQLite and does not demonstrate PostgreSQL migration execution.

## Approved generation

Keep authored input, successful generation, approved checkpoint, applied database state and observed live structure separate. A checkpoint is not a migration ledger. See [checkpoints and drift](../../guides/applications/checkpoints-and-drift.md) and [Usage](../../reference/configuration/usage.md).

## Engine migration planning

Engine migration contracts and planning/rendering are implemented. They compare approved target snapshots with supplied baseline/observation facts, emit typed changes and require explicit interventions for unsupported or destructive transitions. Templates render the selected SQL syntax; they do not infer schema differences. There is no `migrate` command group in the included starter CLI.

Read the [migration runtime](../../../../source/engine/python/engine/src/dryv/engine/modules/generation/migrations/runtime.py) and owning [migration tests](../../../../source/engine/python/engine/tests/modules/generation) for exact operations. Database execution clients and external SQL packs must be documented by their owner; their existence is not proof of a runnable workflow here.

## PostgreSQL partition layouts

Canonical storage facets support list/range/hash partitions, bounded calendar series, nested layouts and key compatibility validation. The Engine expands bounds deterministically without a clock and projects layouts only to capable packs. Partitioning is schema meaning, not a Usage placement override. This does not promise automatic data movement, expiry or conversion of populated tables.

## PostgreSQL descriptions

Typed snapshots carry managed namespace/table/column/constraint/index comments separately from structural changes. Description removal and drift are explicit. Generated SQL is pack-owned; credentials and live catalog access remain Client responsibilities.

## PostgreSQL integrity evolution

Migration planning supports the bounded enum/invariant/composite-reference mappings implemented by its contracts and tests. Unsupported expressions or transitions require explicit rejection/intervention rather than weaker enforcement. These Engine capabilities are broader than the SQLite example pack and must not be described as a PostgreSQL example application.

A field can require a character count, inclusive integer bounds or an array of declared text enum values. The migration planner preserves these rules in named checks. Optional columns accept null. A present array must be one-dimensional with no null elements and must meet its declared size bounds. A fixed, anchored ASCII digit or hexadecimal pattern such as `^[0-9a-f]{64}$` is supported for widths 1 through 255. Lowercase ASCII letters and digits separated by single dots or hyphens use `^[a-z0-9]+([.-][a-z0-9]+)*$`.

The planner also recognises four complete rules with `deny` entries for both LF and CR. Each uses an anchored match. The single-line rule also requires a non-whitespace character.

- Single-line text rejects ASCII controls, DEL and whitespace-only values. Spaces inside a name are valid.
- A token rejects ASCII controls, DEL and all Unicode whitespace.
- A scope joins lowercase alphanumeric words with a single dot, underscore, hyphen or colon. For example, `sign-in:email` is valid and `sign-in::email` is invalid.
- An address accepts IPv4 and IPv6, including a compressed address with an IPv4 tail. A port or zone suffix is invalid.

For full Git object IDs, use `^(?:[0-9a-f]{40}|[0-9a-f]{64})$` with explicit CR and LF exclusions. Both widths require lowercase hexadecimal. For multiline text, PostgreSQL's text type already rejects NUL, so `^[^\x00]*$` alone needs no extra regex. The planner retains character limits and rejects unreviewed additions to either rule.

The [reviewed expressions](../../../../source/engine/python/engine/src/dryv/engine/contracts/generation/migrations/patterns.py) identify exact combinations of matches and exclusions. PostgreSQL checks use C collation and explicit Unicode whitespace ranges on UTF-8 databases. A trailing newline fails even where an author's regular expression engine matches `$` before that newline. Other patterns and extra conditions still require a reviewed mapping.

Use a migration pack that declares `field-checks` in its supported operations to render the new length, pattern and array checks. The Engine refuses a pack that would skip them. Replacing an existing check requires review before the old constraint is dropped.

## Portable execution implementations

Operations, queries and schemas remain canonical declarations. Target packs implement a bounded subset; a declared transaction, workflow, event or schedule does not prove runtime execution. Store's [enforcement matrix](../../../../examples/store/README.md#what-the-contract-covers-and-what-actually-runs) records generated, handwritten and declaration-only behavior.

Historical external client procedures, experiments and broader pack claims remain in the [application/store review](../../../design/archive/applications-stores-review.md). They are not installation instructions for this checkout.

## Preserving existing data

Supply the applied storage snapshot and a current database observation before
planning an upgrade. Compare the live catalog with the approved baseline, check
the release checksum and apply only reviewed transactional steps. Keep the ledger
and reconcile the catalog after interruption before retrying.

For an unchanged column definition, declare `renamed_from` on the replacement
field. Ambiguous sources, collisions and simultaneous type conversions require
manual review. A check replacement can use a reviewed intervention with the exact
change ID, instructions and `generated_drop_check: true`. This delegates the
drop to the migration renderer. Apply the replacement in the same transaction.
For new enum storage values, first permit old and new values, backfill through
the typed client, verify old records and then remove the old values. Never
assume an enum rename supplies a data conversion. Manual interventions still
require SQL and verification SQL. The client controls connections and approval.
