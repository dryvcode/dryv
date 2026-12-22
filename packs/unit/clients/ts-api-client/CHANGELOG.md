# Changelog

## 0.2.2

- Resolve embedded imports from Bun and TypeScript when the source folder lives outside the application.

## 0.2.1

- Support embedding the generated sources in an existing app with `standalone: false`.

## 0.2.0

- Group declarations by domain and operations by feature. Emit typed tagged unions, reuse equivalent schemas and share failure decoders.

## 0.1.10

- Send file inputs as `Blob` bodies or individual `FormData` parts. Fetch supplies the media type and multipart boundary.

## 0.1.9

- Inputs that bind several fields to the body send and read one JSON object, with array and nullable field types.

## 0.1.8

- Each operation has a tagged union of its declared failures, with typed payloads.

## 0.1.3

- Allow callers to configure fetch credential mode for cookie-authenticated APIs.

## 0.1.2

- Export generated operations, models, and enums through package subpaths.

## 0.1.1

- Use the configured `package_name` for the generated package manifest.

## 0.1.0

- First release: models, enums, one typed fetch call per HTTP operation, `configureApi`.
# 0.1.5

- Map contract-bound HTTP headers into operation requests while preserving caller options.

# 0.1.4

- Export a source wildcard so consumers can add typed helpers beside generated operations.
- Generate and export `requestBlob` for authenticated binary downloads.

