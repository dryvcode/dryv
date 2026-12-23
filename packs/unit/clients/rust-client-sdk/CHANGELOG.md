# Changelog

## Unreleased

- Serialize the underlying shared revision value in the If-Match header.

- Accept an explicit replay key on client-keyed writes. Reject empty, comma-separated and malformed keys before sending.

- Qualify model references and transport helpers at their use sites, and make paths and requests mutable only when needed. Strip URLs from transport errors.

## 0.1.6

- Fields marked sensitive print as `[redacted]` in `Debug` output. JSON on the wire is unchanged.

## 0.1.5

- Send files as multipart parts or a bytes body with the declared media type. File inputs now take `Upload { media_type, bytes }`.

## 0.1.4

- Inputs that bind several fields to the body send and read one JSON object, with array and nullable field types.

## 0.1.3

- Each operation has a tagged union of its declared failures, with typed payloads.
- Fixed a template syntax error that stopped `src/client.rs` from rendering.

## 0.1.2

- Records with primitive values are typed maps instead of untyped JSON.

## 0.1.0

- Initial reqwest/serde Rust client SDK.
