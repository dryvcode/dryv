# PostgreSQL snapshots

Generates a complete SQL snapshot from canonical persisted schemas and store metadata, including constraints and indexes. Generated snapshots are not migrations: database lifecycle tooling must explicitly assemble and apply releases. The pack fails on unsupported mappings. A reference project uses it against a disposable foundation database only. Runtime API processes never apply generated SQL automatically.

## Lookups and soft delete

A schema lookup (`by` then `order`) becomes one `CREATE INDEX` over those columns, named `ix_<table>__lk_<columns>`; a lookup an index on the same columns already serves adds nothing. When the schema declares a soft-delete marker, lookup indexes and unique indexes cover live records only (`WHERE "<marker>" IS NULL`), so a deleted record never blocks a unique value. An owner field is an ordinary column and needs nothing more.
