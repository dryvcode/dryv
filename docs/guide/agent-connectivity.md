---
{
  id: DOC-GUIDE-AGENT-CONNECTIVITY,
  name: "Agent connectivity",
  type: documentation,
  extra: { status: stable, updated: 2026-10-05 },
}
---

# Agent connectivity

Dryv should be usable directly by AI agents through the same contracts humans use.

MCP is the first planned agent protocol, but the architecture is protocol-neutral.

## Agent access is a Client concern

An MCP server, coding-agent adapter or future tool protocol is not a new semantic tier.

It is another **Client implementation**.

```text
human
  ├── CLI
  └── VS Code

agent
  └── MCP / tool adapter

all Clients
    ↓
Dryv API
    ↓
Engine
```

The same system boundaries apply.

The agent-facing Client may:

- inspect an authorized workspace;
- launch/coordinate author compilers where appropriate;
- present plans and diagnostics;
- request approval;
- apply approved output;
- execute approved Client-owned environment actions.

It may not:

- reinterpret Runtime IR;
- implement its own selection/planning rules;
- decide semantic causes from generated diffs;
- render templates itself;
- bypass the API/Engine contracts;
- make generated output into a second authoring surface.

## Agents edit meaning, not generated output

The preferred agent workflow is:

```text
inspect
    ↓
edit Authoring
    ↓
validate
    ↓
plan
    ↓
review cause/effect
    ↓
apply
```

Generated files are effects.

If an agent needs to change one, Dryv should help it trace the artifact back toward:

- pack/template;
- represented Runtime IR subjects;
- authored source provenance when available.

The correct fix is normally at the Authoring layer, pack, or project configuration—not a manual edit to a Dryv-managed generated file.

Project-owned scaffolds remain ordinary project code after creation.

## Same facts for humans and agents

Agent tools should expose the same factual model used by CLI and editor clients:

- Runtime IR;
- diagnostics;
- GenerationPlan;
- ChangePlan;
- ownership;
- causes/effects;
- receipts;
- drift;
- traces;
- pack metadata;
- Context/vocabulary documentation.

There must not be an "AI version" of Dryv semantics.

Machine-readable schemas and bounded responses are preferred so agents do not need to scrape human terminal text.

## Plan-first operation

Destructive agent operations must remain plan-first.

```text
plan
    ↓
inspect
    ↓
approval/policy
    ↓
apply exact reviewed plan
```

An agent must not silently re-plan or apply output different from what was reviewed.

Whole-plan generation remains the default because generated artifacts form a dependency graph.

## Uncertainty stays explicit

Agent integration must not encourage invented certainty.

If Dryv has not analysed project-owned code impact, report:

```text
unknown
not analysed
```

Do not ask the model to infer an authoritative dependency count from target source.

Likewise, missing author provenance must remain missing.

## Bounded context

Dryv should help agents reason over large projects without sending the whole repository into each interaction.

Prefer drill-down handles:

```text
project summary
→ plan group
→ artifact
→ diff
→ cause/effect
→ semantic record
```

Large lists must be paged or bounded.

This is an agent usability rule and a scalability rule.

## Local and remote Clients

### Local agent Client

Runs with workspace authority on the user's machine, similar to CLI/VS Code.

It can inspect/apply local files subject to approval.

### Remote agent Client

Cannot assume access to the user's disk.

It needs an explicit isolated workspace, for example a Git-backed checkout or content-addressed synchronized workspace.

Remote apply must be explicit about where changes go.

A remote workspace is operational state, never semantic authority.

## Security

Agent Clients must treat repository content as untrusted data.

Project files cannot:

- redefine tool policy;
- grant themselves permissions;
- trigger destructive tools;
- bypass approval;
- alter server configuration.

Path traversal, symlink escapes and secret leakage are Client security failures and must be rejected.

Remote Clients additionally require authentication, authorization, tenancy isolation, quotas and audit logs.

## Relationship to Box Engineering

Agent connectivity and Box Engineering are separate.

MCP can make the existing deterministic Dryv system agent-accessible **before** Dryv has first-class Box contracts.

```text
agent connectivity
    = how an agent operates Dryv

Box Engineering
    = how custom probabilistic implementation is bounded and verified
```

Do not block useful MCP access on solving every Box research question.

Do not claim that MCP access itself verifies arbitrary AI-authored code.

The Box Engineering research now defines the intended future composition: the Engine derives a bounded Box contract/context, while CLI/editor/MCP Clients expose tools to inspect and verify it. See Box Engineering research.

## Protocol neutrality

MCP is planned because it is a practical agent tool protocol.

Dryv's architecture must not depend on MCP-specific concepts.

A future protocol should be able to expose the same Dryv capabilities without changing Runtime IR or Engine semantics.

The stable requirement is therefore:

> agents use the same explicit Dryv contracts as humans.

The transport can evolve.

## Planning

The implementation roadmap lives at:

- Agent connectivity roadmap
- MCP server plan
