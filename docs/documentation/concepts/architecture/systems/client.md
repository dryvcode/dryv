# Client

**Purpose:** the user- and environment-facing system. It connects a caller and a workspace to the API. It is the only system with authority over the caller's machine.

## Owns

- Reading authorised workspace resources and building the virtual workspace.
- Advertising capabilities and executing Environment Protocol operations (`package.inspect`, `package.install`, `provider.ensure`, `process.spawn`) with approval.
- Launching Author Compilers and streaming their output to the API.
- Presenting diagnostics, plans, traces and diffs, and applying approved changes.

## Never

It never interprets IR, selects packs, decides context, chooses paths by convention, renders, or bypasses API/Engine contracts. The Engine decides _why_ environment work is needed; the Client does it.

## Implementation in this repository

The starter Client lives in `source/cli`, uses TypeScript/Bun and runs as `bun run dryvx <command>`. It is never published and talks only to the Engine. It has no Platform login, registry connection or Engine token. See [the starter CLI guide](../../../guides/operations/starter-cli.md).

Published Platform clients and editor extensions are separate products. Their implementations are not part of this repository's architecture reference. A proposed agent adapter would remain a Client; see [agent connectivity planning](../../../../design/planning/agent-connectivity.md).

A Client presents Engine evidence without reconstructing semantic explanations from generated text. It may export accepted Runtime IR for explicit build output or checkpoints; Runtime still owns acceptance and meaning.

## Failure

A Client fails explicitly when the API is unreachable, versions are incompatible, an operation is unsupported, approval is denied, a compiler fails, or changes can't be applied safely. File application and final actions have distinct failure boundaries. A final action can fail after files were applied; retain the journal and diagnostics rather than assuming the workspace was untouched.

## Commands

```bash
bun run source cli typecheck
bun run source cli test
```
