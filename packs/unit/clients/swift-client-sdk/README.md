# Swift Client SDK pack

Generates a dependency-free Swift 6 package using Foundation `URLSession`, async/await and Codable wire types.

Set the base URL to the service origin. Generated requests include the application and group prefixes as well as the local operation path. Pass a precondition as the unquoted revision. The client sends it as one quoted `If-Match` value and omits the header when the revision is absent.

The SDK owns canonical-value enum wrappers, typed models, a reusable `DryvClient`, and one async function per Dryv HTTP operation. Path, query, query-object, header, cookie, JSON body and URL-encoded form bindings are explicit. Use `DryvUpload(mediaType:bytes:)` with `Data` to send multipart uploads and bytes bodies.

Temporal values are represented as canonical wire strings rather than assuming one Foundation date encoding for date-only, time-only, instant and zoned forms. Decimal/money values use `Decimal`. Optional and nullable fields both use Swift optionals; synthesized Codable therefore cannot distinguish every absent-vs-explicit-null case without a dedicated presence wrapper, which remains a documented limitation.

**Provides:** `operation.client`, `schema.types`, `property.enum.types`.

Verification is deferred while the Dryv Engine is under maintenance.

## Declared failures

An operation that declares failures gets a tagged union over them, told apart by the error body's
`code`, with the payload typed. Read it with `<Group><Operation>Failures(error)`; other errors give nothing.
