# Rust Client SDK pack

Generates a reusable async Rust HTTP client package from Dryv HTTP operations.

Set the base URL to the service origin. Generated requests include the application and group prefixes as well as the local operation path. Pass a precondition as the unquoted revision. The client sends it as one quoted `If-Match` value and omits the header when the revision is absent.

- `reqwest` owns transport. Transport errors omit the URL. The `client` module exposes path, query, header and cookie helpers for custom requests.
- `serde` owns model/enum serialization.
- one generated async function represents each HTTP operation;
- path, query, query-object, header, cookie, JSON body and URL-encoded form bindings are mapped explicitly;
- Send files as multipart parts or a bytes body with the declared media type. File inputs now take `Upload { media_type, bytes }`.

The pack preserves canonical enum wire values with custom serde implementations and uses generated Rust identifiers only as target-language representations. Unknown, dynamic, generic and currently unsupported structural values fall back visibly to `serde_json::Value`.

**Provides:** `operation.client`, `schema.types`, `property.enum.types`.

Verification is deferred while the Dryv Engine is under maintenance.

## Declared failures

An operation that declares failures gets a tagged union over them, told apart by the error body's
`code`, with the payload typed. Read it with `<Group><Operation>Failures::from_error(&error)`; other errors give nothing.
