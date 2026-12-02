# MongoDB desired database objects

Activate this pack with an explicit MongoDB store. The generated desired objects reuse existing
query plans; the native adapter renders aggregation pipelines, creates read-only views and
refreshes persisted results by atomic `$out` replacement. The selected physical namespace must
match the configured database. Materialization is not part of an open business transaction.

Apply through `MongoDatabaseObjects` after collections and indexes exist. Existing object
evidence detects definition drift and unmanaged collisions. Replacement/removal requires explicit
intervention. MongoDB catalog operations are not SQL transactions; each completed object records
its evidence before proceeding. Unknown partial deployment outcomes require observation and
review; there is no silent takeover. Native routines remain unsupported on this target.

The object projection also carries typed collection foundations: field validators, required
fields, canonical primary keys and supported unique/nonunique indexes. Explicit mappings select
physical collection names. Canonical keys remain ordinary authored fields; the driver-owned
ObjectId `_id` is a separate technical identity. Reconciliation detects validator and managed-index
drift; it does not drop collections or migrate application data implicitly. Foreign-key guarantees,
PostgreSQL partitions and unsupported native index/constraint requirements fail explicitly.

Logical namespaces remain authored names. Supply an explicit namespace map when constructing
`MongoDatabaseObjects` if the deployment database has a different name, for example
`new Map([["business", database.databaseName]])`. An optional object-identity/name map selects
physical view names. Collection mappings likewise resolve canonical schema identities to physical
collection names; changing them requires observed migration review instead of implicit renaming.
