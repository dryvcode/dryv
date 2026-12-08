---
{
  id: DOC-GUIDE-CAUSE-AND-EFFECT,
  name: "Cause and effect in generation",
  type: documentation,
  extra:
    {
      status: draft,
      updated: 2026-10-05,
      code:
        [
          source/engine/python/engine/src/dryv/engine/modules/generation,
          source/apps/cli,
        ],
    },
}
---

# Cause and effect in generation

Dryv generation must be auditable.

A user should be able to answer both directions of the generation relationship:

```text
CAUSE  ──▶  EFFECT

meaning / configuration / pack / template
                  │
                  ▼
        generated artifact change
```

and:

```text
generated artifact
        │
        ▼
why does this exist?
why did it change?
what depends on it?
```

This is a product and architecture principle, not only a CLI presentation feature.

## Rule

Dryv must retain enough deterministic evidence to explain why an artifact was selected, planned, rendered and changed.

The explanation must come from Dryv's actual contracts and generation graph. Clients may present that evidence, but they must not infer a competing explanation.

The **Canonical Runtime IR remains the only semantic authority**. Cause/effect analysis observes generation; it does not create another semantic model.

## Cause chain

A generated artifact may be affected by several independent determinants:

- canonical Runtime IR records;
- usage configuration and pack activation;
- pack inputs and capability bindings;
- selection and partition decisions;
- planned paths, symbols, dependencies and exports;
- pack and template resources;
- template requirements and materialized context;
- renderer provider/version/configuration;
- file-stage generation actions;
- existing workspace state, when detecting drift.

A change may have more than one cause. Dryv should report all causes it can prove rather than choose one arbitrary explanation.

For example:

```text
schema users.User changed
    ↓
selection storageSchemas matched users.User
    ↓
template entity selected
    ↓
src/users/user.entity.ts planned
    ↓
projected context changed
    ↓
rendered output changed
```

## Effects

Effects are not limited to file bytes.

The planner already knows structural generation relationships, so effects may include:

- artifact created, modified or deleted;
- planned path changed;
- generated symbol changed;
- generated dependency changed;
- export changed;
- another generated artifact became dependent on the changed artifact;
- scaffold became orphaned;
- workspace drift conflicts with the newly desired output.

Dryv should distinguish an exact generated-graph effect from an effect that requires language-aware analysis of project-owned source.

For example, Dryv may know exactly that a generated symbol changed and which generated files depend on it. Counting references inside hand-written TypeScript, Rust, Go, Java or Dart requires a language-aware analyzer and must not be guessed by the core Engine.

## Authoring provenance is evidence, not meaning

Authoring implementations may provide source locations for canonical records.

That provenance should allow an explanation such as:

```text
IR: schema users.User
authored at contracts/users.ts:42
```

However, authored source is not a second semantic input to generation.

If an authoring source file or compiler version changes but compiles to identical Canonical Runtime IR, that change alone must not cause regenerated semantic output.

```text
author source changed
    ↓
Compiler
    ↓
Canonical Runtime IR unchanged
    ↓
no semantic generation change
```

Compiler identity and source locations remain useful provenance for auditing how the Runtime IR was produced.

## Cross-run analysis

A generation trace explains one run. Cause/effect analysis compares the deterministic evidence from the previous applied generation with the current desired generation.

Conceptually:

```text
previous generation evidence
            +
current generation evidence
            +
current workspace state
            ↓
      cause/effect analysis
            ↓
        change plan
```

The comparison should classify changes such as:

| Cause                      | Evidence                                                   |
| -------------------------- | ---------------------------------------------------------- |
| Runtime IR change          | canonical record fingerprint changed                       |
| Pack change                | resolved pack/resource fingerprint changed                 |
| Template change            | template dependency fingerprint changed                    |
| Usage/configuration change | activation/input/binding fingerprint changed               |
| Renderer change            | provider/version/configuration fingerprint changed         |
| Manual drift               | workspace content differs from Dryv's last-applied content |

The same evidence can support incremental generation: an artifact whose complete deterministic inputs are unchanged does not need to be rendered again.

## Drift

For a managed file, Dryv should distinguish the last content it applied, the content currently on disk and the content now desired.

Let:

```text
B = last content Dryv applied
C = current workspace content
D = newly desired content
```

Then:

| Comparison                  | Meaning                                  |
| --------------------------- | ---------------------------------------- |
| `B = C = D`                 | unchanged                                |
| `C != B`, `D = B`           | manual drift only                        |
| `C = B`, `D != B`           | generation change only                   |
| `C != B`, `D != B`, `C = D` | workspace already matches the new result |
| all differ                  | manual drift and generation change       |

Scaffold files remain project-owned after creation and must not be treated as managed drift.

## Planning and application

Cause/effect analysis must preserve the existing rule that the Engine plans the complete artifact graph before rendering.

The intended shape is:

```text
Canonical Runtime IR
        ↓
GenerationPlan
        ↓
render / evaluate
        ↓
ChangePlan
        ↓
Client approval and apply
```

`GenerationPlan` remains the deterministic pre-render artifact structure.

A future persisted `ChangePlan` may contain the evaluated creates, modifications, deletions, drift, causes, effects and approval information for one generation. It must be derived from the GenerationPlan and generation evidence, not replace planning.

## Ownership

Responsibilities stay separated:

- **Engine** decides semantic, selection, planning, context and generation cause/effect relationships.
- **API** transports those contracts without reinterpreting them.
- **Client** reads the real workspace, detects current file state, presents explanations and applies approved output.
- **Template Server** analyses and renders its template syntax; it does not decide causes, paths or ownership.

The Client may contribute workspace facts such as current file hashes, but it does not invent semantic explanations.

## User-facing goal

Normal generation should remain concise, while preserving deeper explanations on demand.

A user should eventually be able to ask questions such as:

```text
dryv why src/users/user.entity.ts
dryv explain change
dryv explain ir users.User
dryv status
```

and receive answers backed by the same generation contracts used by the Engine, API, CLI and editor clients.

Verbose information may be stored outside the main terminal output, but the audit trail must remain deterministic and machine-readable.

## Current foundation

Dryv already has much of the required single-run evidence:

- the Planner records artifacts, subjects, symbols, generated dependencies, exports and provenance;
- generation traces record phase nodes and artifact trace references;
- replay digests cover semantic IR, packs, plans, template closures, template requirements, projected context and rendered bytes;
- template analysis identifies the exact context requested by a template;
- generated artifacts distinguish managed and scaffold ownership;
- author compilers already support canonical-record source locations.

The remaining work is primarily to preserve this evidence end-to-end, retain the necessary applied-generation state, add finer fingerprints where a combined digest cannot identify the exact cause, and compare previous versus current generation deterministically.

See [tracing and determinism](../reference/general/tracing.md) for the current trace contract and [architecture](architecture.md) for system ownership.
