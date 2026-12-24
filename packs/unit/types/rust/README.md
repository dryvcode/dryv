# Rust types pack

Generates one crate holding a serde model for every Schema, a Rust enum for every enum, a tagged enum for every union property and a typed map for every record property in the contract. Other packs and handwritten code depend on it, so each type exists once.

With `representation: internal`, each member references a schema. The tag and schema fields appear in the same object. By default a union is carried as `{"<discriminant>": "<member>", "value": ...}`, the [canonical union value](../../../../docs/documentation/reference/ir/properties.md).

The pack provides `schema.types`, `property.enum.types` and `property.types`. Bind the first two for JSON-RPC and all three for HTTP.

```yaml
bind:
  schema.types: { $ref: "#/packs/types" }
  property.enum.types: { $ref: "#/packs/types" }
```

Input `crate_name` (default `dryv_types`) is the Cargo package name. Give the consuming packs the same name as `types_crate`, and the dependency as `types_dependency`.

## Named property types

Each reusable primitive and temporal property becomes its own type, so a user ID cannot be passed where another ID belongs. UUIDs use `uuid::Uuid`, instants use `time::OffsetDateTime`, dates use `time::Date`, and integers follow the declared width and signedness. Length, range and pattern constraints are checked when a value is read or constructed. Other temporal kinds are carried as strings.

String formats with a precise shape are checked the same way: SemVer, email, URL, URI, hostname, IPv4, IPv6, E.164, slug, hex colour, base64, hex, ULID, JWT, MIME type, locale, language tag, and country and currency codes (shape only, not the official lists). Loose phone numbers, paths, file names and document formats (regex, HTML, Markdown, JSON, YAML, XML, CSV) stay plain text.

A list field with a minimum or maximum item count is checked when it is decoded. Set `deny_unknown_fields: true` to reject fields the contract does not declare, for example in a settings crate where a misspelled key must not be ignored.

## Enums shared with another application

Two applications can share selected definitions. Bind the consumer’s schema.types, property.types and property.enum.types slots to one provider and configure shared_types_crate and its Cargo dependency. Each matching canonical definition is re-exported. Unbound slots keep their local definitions. Select only public shapes in the provider. Use the same HTTP representation and unknown-field policy across the boundary.

```yaml
public-types:
  inputs:
    crate_name: public-types
    shared_types_crate: settings-types
    shared_types_dependency: '{ path = "../settings" }'
  bind:
    property.enum.types: { $ref: "#/packs/settings-types" }
```

Enums the bound pack does not generate are declared as usual. With `workspace_dependencies: true` the shared crate comes from `[workspace.dependencies]`.

## Domain files

A group owns its models, enums and property definitions. Each file may provide several symbols. Consumers use their shared Cargo dependency and import a type such as `identity::Credentials`. Set `http: true` for the HTTP transport representation used by the Rust client and Axum. Use the same selection or a superset of both consumers.

## Shared RPC types

Enable `rpc: true` on the Rust types activation and supply `runtime_dependency` or `workspace_dependencies: true`. One failure enum carries the sender’s required payload and the receiver’s optional payload through distinct type parameters. Both transports import that enum. Domain modules own the operation methods and service traits. The client root owns connection lifecycle and subscriptions.

## HTTP properties

HTTP models retain named primitives and temporal types. An instant with declared precision normalizes clock values to UTC and serializes exactly the authored number of fractional digits. Invalid wire timestamps and constrained strings fail deserialization. HTTP failures live in their group with a public failure index.

An HTTP file property aliases the shared `Upload`. The Axum request reader checks media type and size before constructing the model.

A derived property keeps its family in the generated identifier. Within the same group, `Name.short` and `Text.short` become `NameShort` and `TextShort`. The group prefix stays on the crate-wide symbol.

A single activation can enable both `http` and `rpc`. Its `failures` module exports the HTTP definitions alongside the RPC conversions. Both clients and both servers can share the same schema values.
