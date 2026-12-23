# Rust Client SDK pack

Generates a reusable async Rust HTTP client package from Dryv HTTP operations.

Set the base URL to the service origin. Generated requests include the application and group prefixes as well as the local operation path. Path parameters encode spaces as `%20` and literal plus signs as `%2B`. Pass a precondition as the unquoted revision. With shared types, construct the revision using the generated property type. The client sends it as one quoted `If-Match` value and omits the header when the revision is absent.

- For a write with client idempotency, supply `replay_key: &str` immediately after the client. Reuse the same key for retries of that request. A different logical write needs a new key. The operation sends exactly one `Idempotency-Key`, replacing a client default.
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

## Shared HTTP types

Bind `schema.types`, `property.types` and `property.enum.types` to one `unit/types/rust` activation with `http: true`. Set `types_crate` and `types_dependency` to its Cargo package and dependency value. A standalone consumer owns its definitions when these inputs are absent. Group modules expose types and contain one module per feature. Complete JSON inputs reuse their serializer. A path field, query parameter or alternate representation requires separate binding.

For a browser redirect, call the generated GET operation’s `<name>_path(&input)` helper. It uses the same path escaping and query serialization as the fetch call. Navigate the browser to that relative path. Axum exposes the corresponding route as `<NAME>_PATH` in its feature module.

Request components, response models and upload representations reuse the shared types.

## Responses by outcome

The default client disables automatic redirects. A custom HTTP client supplies its own redirect policy.

Bind shared Rust types for an operation with one response per union member. Each member needs a distinct status. The generated function returns a response enum with a variant for each outcome. Each variant carries response headers. For a JSON response, the body holds the corresponding member of the shared result union. A header-only redirect has no body. An undeclared status returns an error. A response that omits a required header or sends content for a bodyless outcome also fails.

The [loopback test](../../../../source/sdk/tests/integration/axum-outcomes.ts) covers a receipt, a pending job and a redirect. Ordinary array operations return a vector of the result type.
