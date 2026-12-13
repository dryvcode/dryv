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

## Checking a pack

`bun run dryvx pack validate packs/<layout>/<purpose>/<name>` checks a manifest and its templates. Packs with a build check generate with the CLI, compile the result and run it: `bun source/sdk/checks/rpc-packs.ts` (types, JSON-RPC server and client, CLI commands and MCP server) and `bun source/sdk/checks/sqlite-pack.ts`. Both need Cargo. Other packs do not have a build check yet.

Pack definitions use the repository's [Apache License 2.0](../LICENSE). Code-emitting template material under `packs/*/*/*/templates/` uses [0BSD](LICENSE-0BSD).
