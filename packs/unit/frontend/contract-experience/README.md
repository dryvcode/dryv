# Contract experience projection

Produces schema, operation, view and theme JSON for generated web, Compose and SwiftUI presentation runtimes. The JSON is a disposable projection of canonical Runtime IR, never a separately authored domain model. Examples come only from schema examples. Forms bind collect parts to operation input schemas; detail/list bind present parts to output schemas. Unsupported scalar types and unbound view parts fail generation explicitly. Current supported form values are bounded strings and scalar enums; named schema references and arrays are supported for presentation. Localization and brand tokens are explicit usage inputs. Validation and client SDKs remain independently generated from the same contracts.

Verify with a reference project's generation and contract parity suite before promotion. Do not silently widen unsupported types.
