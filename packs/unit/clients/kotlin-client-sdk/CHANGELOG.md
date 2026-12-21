# Changelog

## 0.1.8

- Fields marked sensitive print as `[redacted]` in `toString()` output. JSON on the wire is unchanged.

## 0.1.7

- Use `DryvUpload(mediaType, bytes)` with `ByteArray` to send multipart uploads and bytes bodies.

## 0.1.6

- Inputs that bind several fields to the body send and read one JSON object, with array and nullable field types.

## 0.1.5

- Each operation has a tagged union of its declared failures, with typed payloads.

## 0.1.4

- Records with primitive values are typed maps instead of untyped JSON.

## 0.1.3

- Input types of operations that share a name across groups carry the group name.

## 0.1.0

- Initial Kotlin 2.4.20 / Ktor Client 3.6.0 SDK.
