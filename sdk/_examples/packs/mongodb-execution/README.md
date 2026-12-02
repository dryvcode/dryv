# MongoDB durable execution participant

`MongoExecutionParticipant` implements the execution pack's native participant interface. Register
it by canonical store identity in `DurableExecution`'s optional participant map. The coordinator
remains PostgreSQL; MongoDB business writes, result validation, receipt and outbox records share
one native session transaction. A participant does not emulate a SQL ledger or transaction manager.

Configure root aliases `#dryv-mongodb`, `#dryv-persistence` and `#dryv-execution` to the selected
pack runtime outputs. Register explicit schema-to-collection mappings and custom handlers.
Workers use participant receipts for lost-checkpoint recovery and compensation. Relaying committed
outboxes permits duplicate transport copies; the existing durable inbox deduplicates effects.
An injected invalidator runs after commit and can repeat after receipt recovery. Retain pinned
plans and authorization adapters for old work. Use disposable infrastructure for proofs.
