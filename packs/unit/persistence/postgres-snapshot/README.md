# PostgreSQL snapshots

Generates a complete SQL snapshot from canonical persisted schemas and store metadata, including constraints and indexes. Generated snapshots are not migrations: database lifecycle tooling must explicitly assemble and apply releases. The pack fails on unsupported mappings. A reference project uses it against a disposable foundation database only. Runtime API processes never apply generated SQL automatically.
