---
{
  id: DOC-REFERENCE-GENERAL-WORKFLOW-CAPABILITIES,
  name: "Workflow capabilities and canonical test IR",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-10-06,
      code:
        [
          source/engine/python/engine/src/dryv/engine/contracts/engine/capabilities.py,
          source/apps/shared/workflows.ts,
          source/apps/cli/src/capabilities/workflows.ts,
          source/apps/vscode/src/core/workflows.ts,
          source/engine/python/engine/src/dryv/engine/resources/canonical_ir,
        ],
    },
}
---

# Workflow capabilities and canonical test IR

Dryv presents capabilities in terms of supported product workflows.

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

Clients compose those Engine facts with Client-local workflows such as `pack.init`, `pack.inspect`, `pack.doctor`, `author.init`, `author.inspect` and `author.doctor`. A workflow not implemented by the current Client/Engine composition is reported explicitly as unsupported rather than inferred from low-level primitives.

`dryv capabilities` is the human/machine inspection surface for this composed workflow catalogue.

## Shared Client catalogue

Client-owned workflows live in one shared catalogue under `source/apps/shared/workflows.ts`. CLI and VS Code consume that same typed source rather than maintaining parallel workflow lists. The catalogue includes project build/validation/generation, pack and author development workflows, Template Server workflows and server-manifest workflows.

`dryv capabilities` exposes the composed catalogue in CLI human/JSON form. VS Code exposes the same composition through **Dryv: Workflow Capabilities** after reading the connected Engine's workflow list.

A future MCP Client should import/use this same application contract. Implementing the MCP transport/server itself belongs to the separate Agent Connectivity roadmap; Developer Artifact Tooling does not create an MCP-only semantic path.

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
- HTTP, WebSocket and schedule operation facets;
- web, mobile, desktop, CLI and embedded surface kinds.

`canonical_ir_coverage_gaps()` compares the sample directly with the selection contract constants. Adding a new selectable subject, role, facet or surface kind therefore makes the Engine test fail until the canonical sample is updated.

Pack developer workflows use this Engine-owned sample by default. A pack author does not need to create a `dryv.ir.yaml` just to validate or test an ordinary reusable pack.

Custom semantic cases may be added explicitly by future pack-test workflows when a pack needs meaning not exercised by the canonical corpus.
