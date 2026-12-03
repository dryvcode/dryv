---
{
  id: DOC-GUIDE-README,
  name: "Guide",
  type: documentation,
  extra: { status: stable, updated: 2026-10-05 },
}
---

# Guide

How Dryv works, from the idea down to each system. Start here.

1. [Vision](vision.md): why Dryv exists, and the design check for new concepts.
2. [Architecture](architecture.md): tiers, systems, pipeline, repository layout, versions. This is the single source for all of them.
3. [Cause and effect](cause-and-effect.md): why generation must remain auditable from deterministic causes to generated effects, and back again.
4. [Agent connectivity](agent-connectivity.md): how AI agents connect to Dryv without creating a second semantic or generation path.
5. [Glossary](glossary.md): canonical vocabulary, taken from the real IR contracts.
6. [Concepts](concepts/README.md): how authoring, Runtime IR, the Engine, templating, usage and execution behave.
7. [Systems](systems/README.md): one page per system (Client, API, Engine, Author, Compiler, Template Server).
8. [Applications, stores and evolution](applications-stores-and-evolution.md): composition, selection, portable approval and PostgreSQL migrations.
9. [Starter CLI](starter-cli.md): clone and run the Engine-only CLI included in this repository.
