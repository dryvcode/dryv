# Kotlin Client SDK pack

Generates a Kotlin 2.4.20 JVM SDK using Ktor Client 3.6.0 and kotlinx.serialization 1.11.0.

The SDK is coroutine-first and owns typed serializable DTOs, canonical scalar enum wrappers, a reusable Ktor client transport and one suspend operation function per Dryv HTTP operation. Path, query, query-object, header, cookie, JSON body and URL-encoded form bindings are explicit. Use `DryvUpload(mediaType, bytes)` with `ByteArray` to send multipart uploads and bytes bodies.

Required nullable schema fields remain required during kotlinx.serialization decoding because they have no default value. Optional fields use nullable values with a null default, so optional omitted-vs-explicit-null presence remains a documented limitation. Decimal/money, UUID and temporal wire values remain exact strings in this baseline rather than introducing JVM-specific serializers into the shared wire vocabulary.

**Provides:** `operation.client`, `schema.types`, `property.enum.types`.

An Android reference project exercises SDK compilation and generated serialization round trips alongside a Compose Android consumer. The JVM toolchain is configurable through `jvm_version`; emitted Java and Kotlin bytecode both target Java 17 for Android compatibility. Standalone builds use Maven Central; Android composition declares the same plugin versions at its root.

## Declared failures

An operation that declares failures gets a tagged union over them, told apart by the error body's
`code`, with the payload typed. Read it with `<Group><Operation>Failures.from(exception)`; other errors give nothing.
