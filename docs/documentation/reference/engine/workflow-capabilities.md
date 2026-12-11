# Workflow capabilities and canonical test IR

Dryv presents Engine capabilities in terms of supported workflows. The included starter CLI exposes only commands registered in `source/cli/src/cli/program.ts`; workflow identifiers are not command names.

Examples:

```text
project.build
project.validate
project.plan
project.generate
pack.validate
author.test
template-server.doctor
server.validate
```

A Client may still negotiate low-level execution and transport facts internally, but those facts are not the product capability vocabulary.

## Engine workflows

The Engine advertises the semantic workflows it actually implements:

```text
project.validate
project.plan
project.generate
pack.validate
pack.test
author.validate
author.test
```

Renderer-dependent workflows are advertised only when the Engine has a renderer connection. For example, `pack.test` and `project.generate` require rendering, while `pack.validate` can still validate a raw-only pack without a renderer and returns a typed readiness diagnostic when rendered resources require one.

Clients compose those Engine facts with their own local behavior. The starter CLI implements `pack init`, `pack inspect`, `pack doctor` and project/server commands. Run `bun run dryvx info` to inspect the connected Engine workflow list, or `bun run dryvx --help` for the actual command surface.

## Starter client catalogue

The typed workflow catalogue is `source/cli/shared/workflows.ts`; command and automation parity entries are `source/cli/src/cli/parity.ts`. The catalogue includes identifiers inherited from broader client designs. Its `implemented` markers alone do not prove a starter CLI command exists: `author`, `template-server` and `capabilities` are not registered command groups. The Engine author validation/test endpoints remain available to API clients.

The public repository does not contain an editor implementation. Future client integrations must use the ordinary Engine/API contracts and preserve the same trust and semantic boundaries.

## Internal negotiation is separate

The following remain internal implementation/negotiation facts where required:

- Engine protocol operations such as `prepare`;
- workspace transport kinds;
- environment operations;
- WebSocket/streaming transport;
- Git/executable availability;
- resource bundle formats.

They may be inspected by implementation code but should not be presented as answers to “what can Dryv do?”.

## Engine-owned canonical Runtime IR

Dryv owns a canonical sample Runtime IR corpus under:

```text
dryv.engine.resources.canonical_ir
```

The first scenario is `complete`.

It is loaded through the ordinary `dryv.ir/v1alpha1` loader and then passed through ordinary Runtime IR semantic validation. It is not a special semantic model.

The complete scenario intentionally exercises:

- every current selection subject;
- tag selection across every subject family;
- every closed schema, operation, view, policy, event and workflow role;
- the schema storage facet;
- HTTP, WebSocket, RPC and schedule operation facets;
- web, mobile, desktop, CLI and embedded surface kinds.

`canonical_ir_coverage_gaps()` compares the sample directly with the selection contract constants. Adding a new selectable subject, role, facet or surface kind therefore makes the Engine test fail until the canonical sample is updated.

Pack developer workflows use this Engine-owned sample by default. A pack author does not need to create a `dryv.ir.yaml` just to validate or test an ordinary reusable pack.

Custom semantic cases may be added explicitly by future pack-test workflows when a pack needs meaning not exercised by the canonical corpus.
