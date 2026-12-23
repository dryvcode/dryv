# TypeScript API client pack

Generates a framework-free TypeScript client package: interfaces for every schema, enums, and one typed `fetch` call per HTTP operation. Any TypeScript frontend can use it; `frontend/react-native-app` binds it.

Set the base URL to the service origin. Generated requests include the application and group prefixes as well as the local operation path. Pass a precondition as the unquoted revision. The client sends it as one quoted `If-Match` value and omits the header when the revision is absent.

| IR             | Generated                                                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| schema         | `src/<group>/models.ts`: an interface                                                                                          |
| enum           | `src/<group>/enums.ts`                                                                                                           |
| HTTP operation | `src/<group>/<feature>/<operation>.ts`: `operation(input, options?)` → `Promise<ApiResult<T>>`                                 |
| —              | `src/transport.ts` (`configureApi`, `request`, `requestBinary`, `requestBlob`), `src/index.ts`, `package.json`, `tsconfig.json` |

Each group owns its models, tagged unions, enums and failure definitions. Operations use shared decoders for identical failure sets and expose the operation-specific names.

Send file inputs as `Blob` bodies or individual `FormData` parts. Fetch supplies the media type and multipart boundary.

Each call takes the operation's single input, like props: a schema input is its model (`createUser({ displayName })`), named fields an object (`getUser({ id })`). The call places each field where HTTP binds it (path, query, body or header). Caller-provided request options and headers are preserved, with contract-bound headers added for that operation. Results never throw for HTTP errors: `{ ok: true, data }` or `{ ok: false, status, message }`.

Configure once: `configureApi({ baseUrl: "https://api.example.com", headers, credentials: "include" })`.
Credential mode is optional per client, and individual operations can override
it through their `options` argument.

The generated package exposes operation, model, enum, and source subpaths. The
source wildcard lets applications add typed API helpers alongside generated
contracts, while specific operation/model/enum exports keep their documented
paths:

```ts
import { listUsers } from "@fixture/api-client/core/users/list-users";
import type { UserProfile } from "@fixture/api-client/core/models";
import { requestBlob } from "@fixture/api-client/transport";
```

**Provides:** `operation.client` (the calls), `schema.types` (models), `property.enum.types` (enums).

Set `standalone: false` to generate the client sources and local TypeScript configuration for an existing application. Bun resolves the generated imports from that configuration even when the application lives in a different folder. Map the configured `package_name` to the generated `src/index.ts` and its subpaths to `src/*` in the application’s TypeScript configuration. Standalone generation is the default.

The generated package manifest uses `package_name` for its package name and the
optional `package_private` boolean to prevent publication of project-internal
clients. It defaults to `false` for distributable client packages.

Response contracts include named composite objects, keyed scalar/reference maps and GeoJSON geometry fields. Map values that need further structure should use named schema, composite or record references; inline structural record expressions require an explicit mapping and are represented as `never` rather than silently widened. Localized text remains an ordinary reusable project schema; the client imposes no fallback policy. Array outputs preserve their element model type. Imports use generated package addresses, including the transport, so emitted code contains no parent-relative imports.

Set `camel_case_fields: true` when the API serializes model and composite fields in camelCase. The default preserves authored names. Set `extra_export` to a module specifier to re-export a consumer-maintained module from the package entry point. The consumer supplies that module. `requestBinary` returns the response stream and `requestBlob` buffers it. Both honor the configured fetch redirect policy.

## Declared failures

An operation that declares failures gets a tagged union over them, told apart by the error body's
`code`, with the payload typed. Read it with `<operation>Failure(result.error)`; other errors give nothing.

For an operation with one response per union member, switch on `result.data.member` after checking `result.ok`. Each member exposes its response headers. A JSON member also exposes `body`. Fetch uses manual redirect handling so a declared redirect can be distinguished from its destination. A runtime that hides redirect details returns a failed result. Missing required headers, unexpected success statuses and invalid body framing also fail.
