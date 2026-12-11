# Open questions before implementation

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../../README.md) before implementing or running anything.

Nothing in this file should be guessed by the implementation AI.

## 1. Runtime layout and package identity — resolved

Locked:

```yaml
# inject
# layout omitted

layout: unit

package:
  name:
    $ref: "#/inputs/package_name"
  import_root: lib
```

`layout` is scalar. Inject is the default. Package runtime metadata stays separate from layout and minimal.

Remaining implementation detail: finalize the typed internal reference used by `package.name` and whether `import_root` is always required or only when cross-unit artifact addressing needs it.

## 2. Destination syntax — resolved by Usage redesign

The proposed `dryv.yaml` change separates destination declarations from pack activations:

```yaml
destinations:
  mobile:
    path: apps/mobile

packs:
  mobile:
    destination: { $ref: "#/destinations/mobile" }
```

A normal single-output activation uses `destination`.

A pack with declared multiple output slots may use `destinations.<slot>`, with every ref targeting a code destination (`#/destinations/<name>`).

IR serialization destinations live separately under `destinations.ir`.

## 3. Unit identity

Need an exact planner model for:

- root-owning activation;
- unit destination;
- contributor activations;
- handwritten inject-only destination;
- collision rules across contributors.

## 4. Package addressing

Need to decide the generic package metadata required for cross-unit consumption.

Likely requirements:

- package name;
- optional import root;
- workspace root;
- package-relative artifact path.

Do not require an ecosystem field merely to drive Engine behavior.

## 5. Bound-provider context

Need exact demand-driven context for global/root templates that need to know about a bound package/provider.

Do not overload `file.dependencies[]` when the dependency is unit-level rather than subject/file-specific.

## 6. Usage command placement — resolved

Project command choices and overrides live on the destination/unit:

```yaml
destinations:
  backend:
    path: apps/backend
    choose: { js.package_manager: pnpm }
    actions:
      final:
        typecheck: { disable: true }
```

This naturally supports several environments in one workspace and also works for inject-only handwritten destinations.

## 7. Candidate keys — resolved; group overlap remains open

Grouped command patterns expand before candidate keys are derived.

The candidate key is deterministic:

```text
candidate.id when present
otherwise expanded run[0]
```

Therefore:

```yaml
commands:
  - run: [(pnpm|bun|yarn), add]
  - run: [npm, install]
```

provides candidate keys `pnpm`, `bun`, `yarn` and `npm`.

Explicit candidate IDs remain available for individually authored candidates when `run[0]` is not a useful stable key.

One edge case remains open: the same key may legitimately appear in more than one conceptual choice group, for example `bun` as both a package manager and a runtime. Do not solve this with hidden inference. If real packs require overlapping groups, add the smallest explicit group-binding field.

## 8. Choice/default behavior — resolved

Single-candidate actions use their only command.

Multi-candidate actions resolve through a compatible pack `choose` group.

The first group option is the default. Candidate declaration order does not need to duplicate group option order because grouped command compression may naturally reorder authored runs.

Destination `dryv.yaml` may persist a different option. Dryv never selects based on PATH, lockfiles or installed executables.

## 9. Cross-pack action ordering

Within one pack/stage, YAML mapping order is the requested sequence.

When several packs contribute actions to one unit, same-stage same-ID actions are batching points.

Need exact deterministic merge rules for:

- compatible ordering constraints;
- contradictory relative order;
- an action requested by one pack before another pack introduces an intermediate action;
- custom action IDs shared accidentally versus intentionally.

Contradictory ordering must fail planning rather than silently using activation/load order.

An `after` reference to an action that does not exist in the same stage is also a planning error.

## 10. Action compatibility and batching

Need the precise compatibility test for merging same-ID actions.

At minimum the planner must consider:

- stage;
- action ID;
- expanded candidate support;
- selected/project command implementation;
- ordered `dependencies.args` behavior;
- file extension filters;
- ordering constraints.

For `install`, runtime/dev are dependency scopes inside the same logical action rather than separate action IDs.

Do not deduplicate merely because resolved argv happens to be equal.

## 11. Grouped command expansion — resolved

Grouped argv alternatives are authoring compression only.

```yaml
- run: [(pnpm|bun|yarn), add]
```

expands to three explicit candidates.

If several argv positions contain groups, their alternatives are zipped by index. Cartesian expansion is forbidden.

All grouped positions in one `run` must have the same arity.

A command with a different argv shape gets its own `run`.

No hidden command catalogue is introduced.

## 12. Dependency argv placement and scope cardinality — resolved

Dependency argv placement is represented by ordered `dependencies.args`:

```yaml
dependencies:
  args:
    - dev: { (pnpm|yarn): [-D], bun: [--dev], npm: [--save-dev] }
    - $(name)@$(version)
```

Rules:

- list order is argv order;
- plain entries apply to every dependency scope;
- `runtime:` and `dev:` entries apply only to that scope;
- missing scope entries emit no special args;
- no empty `runtime: {}` declaration is required;
- scoped inner mappings select by the already-selected command candidate key.

Each non-empty dependency scope may produce one invocation of the same logical `install` action.

Do not add a separate `install-dev` action or generic position/precedence fields.

## 13. Known action catalogue

The concept is resolved: Dryv may provide human metadata for common action IDs but never command recipes.

Current candidates:

```text
format
install
typecheck
analyze
test
build
```

`install-dev` is explicitly excluded because dev is a dependency scope, not a separate operation.

Keep the set small. Custom action IDs remain valid.

## 14. Action metadata validation

Need final validation details for actions with no `name`/`description`.

Current direction:

- known action IDs may omit human metadata;
- custom/unusual actions should explain themselves;
- an action should not be a meaningless empty mapping;
- if both name and description are omitted, require some concrete action data such as `extensions`, `dependencies`, `after`, or `commands`.

Finalize the exact rule from real pack examples.

## 15. Managed package dependency materialization

Generated package packs may render merged dependencies into managed manifests.

Need exact context exposure for those templates, but do not create a second dependency model.

Editable/scaffold manifests remain user-owned; Dryv should not directly rewrite them simply to satisfy inject-pack requirements.

## 16. Starter/recipe product model

Need to decide later:

- whether starters/recipes live in the packs repo;
- whether they have their own manifest;
- whether `dryv init` consumes them;
- whether recipe and starter are one concept or two.

## 17. Template filesystem migration

Locked behavior is documented in [07-template-filesystem.md](07-template-filesystem.md): global files require no fake manifest template, ownership is resource-level via `.sf`, and `output.path` is dynamic-only.

## 18. Existing orchestration drafts

The older sibling-pack-`dryv.yaml` orchestration design and the temporary `dryv.cmd.yaml` design are both superseded by this workspace.

Do not implement either unchanged.

The current direction is:

```text
dryv.pack.yaml
  dependencies + choice groups + staged actions + optional command candidates

dryv.yaml
  project composition + destination-scoped environment/action authority

Engine
  resolve/merge/plan

Client
  execute
```

## 19. Usage build settings after the dryv.yaml redesign

The current implementation has a top-level `build` section.

The proposed Usage structural model focuses on:

```text
sources
destinations
authoring
packs
```

Need an explicit decision before implementation:

- keep `build` as an orthogonal fifth section; or
- move cache/default-action behavior to CLI/client configuration.

Do not drop existing build behavior accidentally.

## 20. dryv.lock implementation details

The lock concept is accepted as part of the Usage redesign direction, but exact implementation still needs design:

- local-source hashing;
- pack-content hashing;
- authoring backend/compiler resolution identity;
- behavior when requested Git refs move;
- `dryv lock` / `dryv update` command semantics;
- lock mismatch diagnostics.

The lock must remain generated project reproducibility data, never semantic authority.

## 21. Authoring source options

The proposed Usage tree uses `sources.authoring` and an `authoring` wiring section.

The authoring-specific fields are now `type`, `path`, and `entrypoint`: `type` selects the authoring implementation (`typescript` or `python` today), `path` is the source boundary, and `entrypoint` is relative to that boundary.

Current examples preserve explicit authoring implementation identity without inventing new compiler settings.

The Usage design must support multiple authoring implementations without making file-extension inference authoritative.

## Phase 0 implementation proposals

**Approved by the owner as written (2026-10-04).** Each recommendation below resolves the matching open question above.

These proposals are intentionally conservative. They preserve `v1alpha1`, keep
Runtime IR as the only semantic authority, and move the current manifest
features in place without aliases.

### Unit identity and package addressing (questions 3 and 4)

**Recommendation:** one generated unit is keyed by the code destination plus
the root pack activation. Contributor packs join that unit only when their
activation names the same destination. An inject-only activation without a
root package/project contributes to the destination's implicit inject unit.
The first artifact claiming an output path wins only when the later artifact
is byte-identical; otherwise planning reports a collision with both origins.

Package units expose a typed address consisting of package name, optional
`import_root`, and artifact-relative path. Cross-unit imports use that address;
relative imports may only target artifacts in the same unit. This avoids
ecosystem-specific knowledge in the Engine.

Alternative: make every activation its own unit. Rejected because capability
contributors and generated barrels would then need hidden cross-unit merging.

Migration: current destinations become unit roots, current managed/scaffold
ownership stays resource-level, and the existing pack folder layout is only
renamed in Phase 6.

### Bound-provider context (question 5)

**Recommendation:** expose a demand-driven `unit.bindings` context containing
the requested capability slot, provider pack identity, provider unit address,
and provider artifact references. Keep subject/file dependencies separate.
When a slot is optional and unbound, expose null; when required and unresolved,
fail planning. Provider values come from planned capability bindings, never from
pack-key string tests in templates.

Migration: `needs`, `provides`, and usage `bind` keep their current semantic
roles; existing pack imports continue to use file dependencies until a pack
requests the new unit-level view.

### Choice-group overlap (question 7)

**Recommendation:** add an explicit `group` field to a command candidate only
when one candidate key participates in more than one conceptual choice group.
Candidate keys remain deterministic and no inference is added. Until a real
pack needs overlap, omit the field and reject ambiguous declarations.

Migration: current `requires` has no choice-group meaning; its renderer entries
move to `plugins`. Existing `commands` alternatives are converted to explicit
candidate groups during Phase 4.

### Cross-pack action ordering (question 9)

**Recommendation:** merge actions by stage and ID, preserve each pack's local
mapping order as an ordering edge, then topologically sort the combined graph
using pack activation order only as a stable tie-breaker between unrelated
nodes. Missing `after` references and cycles are planning errors. Same-ID
compatible actions form one batch node.

Migration: current `files` then `final` command stages become action stages;
their existing mapping order supplies the initial edges.

### Action compatibility and batching (question 10)

**Recommendation:** actions batch only when stage, ID, selected candidate,
dependency-argument shape, extension filter, and effective destination policy
all match. Otherwise retain separate invocations with deterministic ordering.
`install` remains one logical action with runtime/dev scopes. Equal argv alone
is not sufficient.

Migration: current command entries become one action contribution each; the
current backend's import cleanup, format and typecheck commands become explicit
actions with the same destination overrides.

### Known action catalogue and metadata (questions 13 and 14)

**Recommendation:** keep the small catalogue `format`, `install`, `typecheck`,
`analyze`, `test`, and `build`. Known IDs may omit labels. Custom IDs must have
`name` or `description`, unless they contain concrete execution data such as
`commands`, `dependencies`, `extensions`, or `after`; an empty custom action is
invalid. Dryv supplies labels only, never command recipes.

Migration: current `commands` IDs retain their names and gain metadata only
where required. `install-dev` becomes an `install` action with a `dev` scope.

### Managed package dependency materialization (question 15)

**Recommendation:** expose merged unit dependencies through a typed
`unit.dependencies` context for managed package-manifest templates. Project and
scaffold units receive dependency requirements and an explicit install action;
Dryv never edits their user-owned manifests directly.

Migration: current pack dependency declarations are empty today, so existing
packs remain unchanged until Phase 1 adds them. The backend's existing package
manager commands remain client-executed actions.

### Template filesystem migration (question 17)

**Recommendation:** implement the locked resource walk exactly: strip renderer
suffix, then terminal `.sf`, and treat directories outside dynamic markers as
static filesystem paths. Global resources are emitted once per activation and
have no fake template entry. Reject static `output.path` segments.

Migration: move current static `output.path` segments into `templates/` folders,
convert `ownership: scaffold` resources to `.sf`, and remove the old field.

### Superseded orchestration drafts (question 18)

**Recommendation:** do not implement sibling-pack `dryv.yaml` or
`dryv.cmd.yaml`. The one workspace `dryv.yaml` owns composition, while pack
manifests own reusable generation declarations and the client owns execution.

Migration: current pack activation and command data are moved into the new
`sources`, `destinations`, `packs`, and `actions` locations; no compatibility
reader is retained.

### Usage build settings (question 19)

**Recommendation:** keep `build` as a small orthogonal Usage section for cache
and default action behavior. It is workspace policy, not source, destination,
or pack identity. `default_action` remains snake_case.

Migration: preserve current `build.cache` and `build.default_action` while
moving only the surrounding usage structure in Phase 3.

### `dryv.lock` (question 20)

**Recommendation:** generate a canonical YAML lock containing the Usage digest,
authoring backend/compiler identity, exact source digests, materialized pack
digests, selected candidates, and resolved unit/action plan digest. Local
sources hash canonical file paths and bytes; Git sources record repository,
revision and content digest. `dryv generate` refuses stale locked inputs with a
diagnostic; `dryv update` refreshes resolution and `dryv lock` writes without
rendering. The lock is reproducibility data, not semantic input.

Migration: no current lock exists. Phase 5 adds it after the new Usage and
action plan are stable, then the backend commits its generated lock.

### Authoring source options (question 21)

**Recommendation:** retain explicit typed source declarations with `type`,
backend/compiler identity, and source location. Support serialized IR and
authoring source as separate source variants; never infer the backend from file
extension. Keep compiler-specific fields opaque to the Engine beyond the typed
contract required to invoke the selected authoring backend.

Migration: the current `source.type` and `backend` fields map into
`sources.authoring`; existing IR sources map into `sources.ir`. No new protocol
version or alias is introduced.

### Current implementation gaps to resolve during implementation

- The existing JSON schemas and parser contracts must reject old `requires`,
  `ownership`, and `commands` forms after their migration phase rather than
  silently accepting both spellings.
- The CLI currently materializes pack sources and executes destination commands;
  Phase 3 and Phase 4 must move those responsibilities without making the
  Engine execute processes.
- Existing pack tests assume the current folder layout and fixture `dryv.yaml`;
  each breaking phase must update those fixtures in the same commit.
- The backend currently uses local and Git pack paths plus `commands`; its
  Usage document and local pack resources are the required end-to-end migration
  proof.

## 22. Compact pack YAML style — resolved

Small declarative objects prefer flow style:

```yaml
plugins:
  - { name: handlebars, extensions: [.hbs] }

inputs:
  package_name: { type: string, required: true }

needs:
  schema.validation: required
  schema.persistence: required
```

This changes presentation only, not semantics.

Normal pack examples place `actions` last.

Expand YAML when compact form would reduce readability.
