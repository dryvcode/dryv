---
{
  id: DOC-REFERENCE-README,
  name: "Reference",
  type: documentation,
  extra: { status: stable, updated: 2026-10-05 },
}
---

# Reference

- [Distribution](distribution.md): published artifacts and repository boundaries.

- [Pack design](general/pack-design.md): manifest, generated-unit, usage, action, and lock contracts.

Normative contracts and the decisions behind them. If the code and a page here disagree, one of them is a bug. Every page lists the code it describes in its `code` frontmatter.

- [Decisions](decisions/README.md): numbered records of _why_ Dryv is shaped this way.

## Runtime IR

| Page                                                                                                                                                                                                                                                                                             | Contract                                                                                |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------- |
| [ir/](ir/README.md)                                                                                                                                                                                                                                                                              | `dryv.ir/v1alpha1`: ownership model and root registries                                 |
| [rpc-protocol](rpc-protocol.md)                                                                                                                                                                                                                                                                  | JSON-RPC wire protocol for generated daemons: framing, errors, notifications, handshake |
| [ir/naming](ir/naming.md)                                                                                                                                                                                                                                                                        | Serialization naming domains and compiler conformance                                   |
| [ir/properties](ir/properties.md) · [schemas](ir/schemas.md) · [policies](ir/policies.md) · [events](ir/events.md) · [operations](ir/operations.md) · [workflows](ir/workflows.md) · [views](ir/views.md) · [parts](ir/parts.md) · [presentations](ir/presentations.md) · [groups](ir/groups.md) | One page per concept                                                                    |

## Client and CLI

| Page                                                      | Contract                                                                                |
| --------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| [cli-interaction](general/cli-interaction.md)             | `dryv.cli.result/v1alpha1`, prompt/no-input rules, TUI parity and agent-safe automation |
| [workflow-capabilities](general/workflow-capabilities.md) | Product workflow capability IDs and the Engine-owned canonical Runtime IR test corpus   |
| [developer-artifacts](general/developer-artifacts.md)     | Pack and Author/Compiler init, inspect, validate, doctor and test workflows             |

## Generation

| Page                                                | Contract                                                                                         |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| [packs](general/packs.md)                           | `dryv.pack.yaml`: selections, templates, output, imports, exports, filesystem                    |
| [actions](general/actions.md)                       | Destination-scoped generation actions for formatting, installing and checks                      |
| [artifact-graph](general/artifact-graph.md)         | Partitions → invocations → files, paths, symbols, edges                                          |
| [template-context](general/template-context.md)     | Template analysis protocol and requirement paths                                                 |
| [context-resolution](general/context-resolution.md) | Demand-driven projection, absence, ordering, errors                                              |
| [context/](context/README.md)                       | Context vocabulary: one page per subject, plus `file`, `pack`, `application`, `group`, `feature` |
| [tracing](general/tracing.md)                       | Trace graph, provenance, determinism, caching                                                    |
| [servers](general/servers.md)                       | Project `servers` settings and standalone server manifests                                       |

## Verification

These contracts are proven by tests, not by documents:

- **Semantic fixtures:** `source/engine/python/engine/tests/fixtures/semantic/catalog.yaml` indexes positive, negative and proposed cases. `source/engine/python/engine/tests/acceptance/test_semantic_fixtures.py` checks the diagnostics and that the digest doesn't depend on insertion order.
- **Real pack proofs:** `source/engine/python/engine/tests/integration/test_real_pack_proofs.py` runs `examples/packs/{nestjs,fastapi-backend,dart-client-sdk}` against `source/engine/python/engine/tests/fixtures/ir/flagship.ir.yaml`. It checks paths, symbols, dependencies, exports and syntax.
- **Renderer conformance:** each `source/plugins/templating/*/tests` suite covers analysis and strict snapshot rendering.
