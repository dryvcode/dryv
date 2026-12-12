# SDK generators

SDK generators turn an API description, usually OpenAPI, into client libraries.

| Tool                                                                 | What it does                                                |
| -------------------------------------------------------------------- | ----------------------------------------------------------- |
| [OpenAPI Generator](https://openapi-generator.tech/docs/templating/) | Generates from Mustache templates, which you can override.  |
| [Kiota](https://learn.microsoft.com/en-us/openapi/kiota/overview)    | Microsoft's generator for API clients in several languages. |
| [Speakeasy](https://www.speakeasy.com/product/sdk-generation)        | Generates SDKs and Terraform output from OpenAPI.           |
| [Fern](https://buildwithfern.com/learn/sdks/overview/introduction)   | Generates SDKs in several languages from API definitions.   |

## How Dryv differs

An SDK generator knows what the API description contains. A Dryv client pack reads the same model as your backend and database packs, so the client and the server come from one source. Dryv has client SDK packs for languages including TypeScript, Python, Go, Rust, Java, Kotlin, Swift, Dart and C#.

## Using them together

| Path                                                                                            | Status    |
| ----------------------------------------------------------------------------------------------- | --------- |
| Generate clients directly with a Dryv client pack                                               | Available |
| Generate OpenAPI with `unit/documentation/openapi`, then run your preferred SDK generator on it | Available |
| Start from an existing OpenAPI file by importing it into a Dryv model                           | Planned   |
