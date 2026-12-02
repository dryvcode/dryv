# Dryv JSON Schemas

These editor-facing schemas describe the existing `v1alpha1` usage, pack and lock documents.
Canonical Runtime contracts and Engine validation remain authoritative. Editor validation checks
shape and reference syntax; Engine also resolves identities, access, capabilities and dependencies.

## Project usage

Point your YAML language server at `dryv.schema.json` using a path relative to the usage file:

```yaml
# yaml-language-server: $schema=../../../source/schemas/dryv.schema.json
version: dryv/v1alpha1
```

Usage declares named authoring and pack sources, code/IR destinations, a default authoring source,
pack activations, actions and build settings. Authoring languages compile shared meaning; usage
selects which packs generate it and where their output goes.

Named `applications` bind an authoring source, canonical application reference and participating
pack activations. Independent authoring roots stay separate. `build.selection` contains repeatable
app/pack/store selectors and explicit dependency inclusion; CLI flags set this in the virtual
usage for a run without rewriting the user's file.

Named `stores` supply PostgreSQL database identities and runtime/admin environment variable
names, never credential values. Persistence activations select a store and destination separately.
`checkpoints` chooses local (default) or repository storage, a relative location and extra tracked
paths. `migrations` selects a SQL pack and project-relative immutable release directory.

## Template packs

Use `dryv.pack.schema.json` for `dryv.pack/v1alpha1`. Packs declare renderer plugins, semantic
selections, templates, explicit output/import/export rules, capabilities and typed inputs.
Template Servers analyze/render syntax; they do not choose workspace paths or infer database
schema changes.

Store-aware persistence packs declare their supported `persistence`, `stores` and `references`
capabilities. A PostgreSQL migration pack declares dialect, renderer, SQL template and supported
change kinds. The Engine supplies typed migration operations and rejects unsupported changes.

## Actions and paths

Actions use explicit argv arrays, with `files` and `final` stages. Destinations choose reusable
actions through references. File actions can format staged output; final actions can run configured
project checks. Environment and filesystem execution belong to the client. Paths are relative to
the root project, with no machine-specific checkout paths.

## Lock documents

`dryv.lock.schema.json` describes resolution choices, source revisions/digests, observed tool facts
and native dependency evidence. It records non-secret environment prerequisite names, never their
values. It does not replace an ecosystem lock file or an approved generation checkpoint.

## Task workspace (optional)

`dryv.yaml` may carry an optional `tasks:` block (`tasksSettings` in `dryv.schema.json`) that
configures the Platform task workspace: `workspace` folder, `idPrefix`, `documents` roots,
`identity`, `quality`, `organization`, `tracking`, `sync.enabled`/`sync.ignore` and `git.track`.
The Engine only checks its shape and ignores it. `dryv.task.schema.json` describes the
`dryv.task.yaml` registry (`version: 1`, `entries` with `path`, `id`, `title`, `type`, `tags`,
`sha256`, `size`, `updatedAt`), which Platform rebuilds from the files; it is separate from
`dryv.lock.yaml`.

## Examples and maintenance

The [cookbook](../../docs/guide/applications-stores-and-evolution.md) explains current
configuration, ownership and commands. The [coordinated fixture](../../sdk/_examples/projects/coordinated/README.md)
provides a portable scratch project. Keep these schemas aligned with typed Engine contracts;
`test_schema_alignment.py` covers public field sets and selection/capability vocabulary. Extend
the current version in place; this work does not introduce parallel contract families or aliases.

PostgreSQL partitioning is defined in canonical schema storage facets, not StoreConnection.
Runtime schema discovery exposes typed list/range/hash/default bounds, composite keys,
nesting and bounded calendar series. Engine validates effective keys, bounds, names and
layout limits; capable persistence packs consume normalized facet projections.

## Client project settings

`workspace.path` defaults to `dryv` and chooses the project-relative tooling folder. It controls
init scaffolding, lockfile discovery and default tooling artifact locations. Explicit source,
destination, checkpoint and migration paths retain their project-relative meaning; changing
this setting does not relocate files. `servers.api` is a simple HTTP(S) endpoint; optional
`servers.templates` maps renderer names to `url` and an optional argv `command`. `ignore` is
an array of gitignore-style client collection patterns. These settings are typed within the
existing `dryv/v1alpha1` contract and do not grant Engine filesystem authority.

## Reusable project commands

The project-level `commands` array contains `{id, run}` declarations with optional `group`
and `optional` metadata. Project actions accept command ID strings alongside existing inline
command objects. The schema checks shape and ID syntax; Engine validation also rejects
missing references, duplicate registry IDs and final-stage file placeholders after resolution.
Registry IDs identify reusable declarations while executable-based candidate and dependency
selection remains unchanged. Standalone pack actions continue using inline commands.
