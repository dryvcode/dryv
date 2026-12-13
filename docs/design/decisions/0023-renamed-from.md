# 0023: Declaring a previous name with `renamed_from`

Status: accepted.

**Context.** A consumer that upgrades existing data cannot tell a renamed field or table from one that was dropped and another that was added. Guessing loses data.

**Decision.** Schema fields and storage may declare `renamed_from`, the name they had before. It states only that the data is the same under a new name. It names no database, language or migration step. It was added to the existing `v1alpha1` contracts in place ([0003](0003-evolve-v1alpha1-in-place.md)).

**Consequences.**

- A previous name must no longer exist in the Schema and can belong to one field only. Storage must not be renamed from its own name.
- How data moves is the consumer's concern. The Rust SQLite pack renames in place and offers a backfill hook.
- Only that pack acts on it so far. A consumer that ignores it still treats a rename as a drop and an add, so check its behaviour before relying on the hint.
