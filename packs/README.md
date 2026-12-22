# Official Dryv packs

Browse [inject packs](inject/) for artifacts written into an existing project and [unit packs](unit/) for a generated unit with its own root. Each pack lives at `packs/<layout>/<purpose>/<name>/`. Its `dryv.pack.yaml` declares its inputs, templates, and outputs.

To follow the development branch, add a Git source and select the pack by its path relative to `root`. This excerpt generates an HTTP operation catalog from the project's authored contracts.

```yaml
sources:
  packs:
    official:
      repository: https://github.com/dryvcode/dryv
      ref: develop
      root: packs

destinations:
  catalog: { path: generated/catalog }

packs:
  catalog:
    source:
      {
        $ref: "#/sources/packs/official",
        path: inject/documentation/http-operation-catalog,
      }
    destination: { $ref: "#/destinations/catalog" }
```

Add the activation to the application's pack list if the project selects packs per application. See the [pack manifest reference](../docs/documentation/reference/packs/manifest.md) and [contributor guide](../CONTRIBUTING.md#official-packs). The [example packs](../examples/packs/) support the runnable examples.

## Required output structure

**Flat generated directories are prohibited for every pack and language.** A directory of unrelated models, operations or failures is a review failure. Prefixing filenames with the group still leaves the directory flat. A single client file containing every domain’s operations also fails review.

Group declarations by their authored domain and put operations in the owning feature. Keep small related definitions together. Use idiomatic packages or modules, with an index for exports and shared infrastructure at the package boundary. For example, a Rust client can expose `identity::auth::sign_in` and take `identity::Credentials` from the same types crate as the server.

The Engine owns semantic identity, dependencies and wire equivalence. Packs map those decisions to imports, types and paths. Generate one definition for each distinct schema, property, enum and failure within a shared target. Reuse equivalent projections and sets of declared failures. Preserve separate actions and share their transport and serialization. Reuse an input or output directly when it has the same wire representation. Split a request body when part of the input travels in a header, path or query.

Reviewers must check both reuse and separation. Equal field lists alone cannot merge distinct concepts. Preserve validation, sensitivity, optionality, nullability, field names and serialization. Test generated paths, imports and behavior in both consumers. Existing violations are migration work and cannot serve as precedent.

## Checking a pack

`bun run dryvx pack validate packs/<layout>/<purpose>/<name>` checks a manifest and its templates. Packs with a build check generate with the CLI, compile the result and run it: `bun source/sdk/checks/rpc-packs.ts` (types, JSON-RPC server and client, CLI commands and MCP server) and `bun source/sdk/checks/sqlite-pack.ts`. Both need Cargo. Other packs do not have a build check yet.

Pack definitions use the repository's [Apache License 2.0](../LICENSE). Code-emitting template material under `packs/*/*/*/templates/` uses [0BSD](LICENSE-0BSD).

### Conditional output

A boolean pack input with `selected: jobs` is computed after application and pack selection. It is true when the named selection matches at least one subject. Projects cannot override it. A template with `when: has_jobs` runs only if that boolean input is true. Use the same flag in dependency manifests and public module declarations. An ordinary boolean input can gate opt-in support in the same way.
