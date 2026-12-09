---
{id: GRP-C56BC2CBD58F,name: Curated root examples,type: documentation,extra: {created_at: 2026-12-09T04:17:59.772Z}}
---

# Curated examples implementation

## Approach

Inventory every example consumer and run baseline checks before moving files. Verify removed pack sources against the separate packs repository, preserving current implementations before any deletion. Move the retained packs and projects to root examples, retaining exactly three packs including project-local sources. Relocate useful authoring consumers, independent fixtures, invalid typing cases and lifecycle regressions into author/compiler tests. Move Engine and CLI acceptance inputs into their owning test fixtures and remove unused demonstration content. Update scripts, paths, package workspaces, lockfiles, editor settings and main-only workflow path filters. Add structural checks and run project compilation, pack generation, conformance, import checks, typecheckers, docs and the full repository checks. Record any pre-existing failures separately and leave changes uncommitted for review.
