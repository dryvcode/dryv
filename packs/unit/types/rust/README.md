# Rust types pack

Generates one crate holding a serde model for every Schema and a Rust enum for every enum in the contract. Other packs and handwritten code depend on it, so each type exists once.

It **provides** `schema.types` and `property.enum.types`. The Rust JSON-RPC server and client packs need both:

```yaml
bind:
  schema.types: { $ref: "#/packs/types" }
  property.enum.types: { $ref: "#/packs/types" }
```

Input `crate_name` (default `dryv_types`) is the Cargo package name. Give the consuming packs the same name as `types_crate`, and the dependency as `types_dependency`.

Temporal values and UUIDs are `String`, and constraints such as length are not enforced.
