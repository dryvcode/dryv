---
{
  id: DOC-REFERENCE-DECISIONS-0013-BUILT-IN-AUTHOR-BACKENDS,
  name: "0013: Built-in authoring backends",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0013: Built-in authoring backends

**Context.** The Engine read `dryv.author.yaml` from the user project, so every authored project had to copy the implementation's manifest and keep it current.

**Decision.** `dryv.yaml` names authored source by language type (`sources.authoring.<name>.type: typescript` or `python`) and separates the source boundary `path` from the compiler `entrypoint`. The Engine bundles the manifest of each known authoring implementation (`dryv.typescript`, `dryv.python`) and resolves the source type from that registry. Projects don't carry a `dryv.author.yaml`. An unknown source type fails during Usage validation. A test keeps each bundled manifest identical to `source/plugins/authoring/<language>/dryv.author.yaml`.

**Consequences.** Adding a backend means adding its manifest to the registry. The example projects dropped their manifest copies. Clients may still show a project-local `dryv.author.yaml` if one exists, but the Engine ignores it.
