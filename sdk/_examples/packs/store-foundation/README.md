# Store-scoped persistence foundation

Activate this example once per logical store with an explicit `store` reference and separate
destination. Engine supplies only selected concrete entities and allowed runtime connection
configuration. References retain typed targets and emit no database foreign key.

This pack demonstrates store isolation and output grouping. It emits basic TypeScript shape and
connection metadata; production persistence implementations and drivers remain pack/application
work. Administrative credentials never appear in template context.

See the [cookbook](../../../../docs/guide/applications-stores-and-evolution.md) and
[coordinated fixture](../../projects/coordinated/README.md) for full usage examples.
