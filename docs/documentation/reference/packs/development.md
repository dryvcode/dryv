# Developer artifact workflows

The starter CLI provides local pack development commands through the ordinary Client → API → Engine contracts. Run them as `bun run dryvx <command>` from this checkout. Engine author validation/test endpoints and renderer package tests are separate interfaces; the starter CLI has no `author` or `template-server` command groups.

## Pack workflows

```text
dryv pack init [path]
dryv pack inspect [path]
dryv pack validate [path]
dryv pack doctor [path]
dryv pack test [path]
```

The historical official-catalog check is separate:

```text
dryv pack catalog validate
```

### Pack validation

The Client collects the local pack directory as a bounded virtual resource. It rejects symlinks and non-regular files and applies file-count, per-file-size and aggregate-size safety limits.

The Engine then:

1. loads `dryv.pack.yaml` through the canonical pack contract;
2. discovers the declared source tree from the supplied virtual workspace;
3. checks template markers, filenames, renderer extensions, ignored resources and ownership;
4. builds a synthetic Usage activation around the Engine-owned canonical Runtime IR;
5. synthesizes explicit providers for declared capability-slot needs;
6. runs the normal planner;
7. for rendered resources, asks the configured Template Server to analyse the template and projects the requested typed context.

The result exposes the discovered resource evidence, including:

- source-relative path;
- static output path;
- template key;
- raw/rendered mode;
- renderer and renderer extension;
- text/binary kind;
- managed/scaffold ownership;
- byte length;
- ignored resources and reasons;
- total source bytes;
- planned artifact count.

Filesystem diagnostics carry a structured source location when an offending resource is known.

A reusable pack does not need its own `dryv.ir.yaml` for this workflow.

For standalone validation and tests, the Engine writes only to a virtual workspace.
The default output root is `__dryv_developer/output/pack`. Each distinct
`templates.<key>.output.destination` gets a separate virtual root under
`__dryv_developer/output/slots/<slot>`. For example, the FastAPI routes pack
uses the default for models and the `routes` slot for routers. In an actual
project, map every named slot in `packs.<key>.destinations` to a declared
code destination in `dryv.yaml`. Project planning rejects missing slots, unknown
slots and references to undeclared destinations.

### Pack doctor

`pack doctor` adds Client/runtime readiness checks:

- every required Template Server is connected;
- the server is ready;
- declared renderer version constraints are satisfied;
- explicitly declared action executables are resolvable.

Doctor observes readiness; it does not reinterpret pack semantics.

### Pack test

`pack test` runs the candidate pack through the normal Engine generation lifecycle using the canonical Runtime IR scenario.

Generated candidate artifacts are materialized only in an isolated temporary workspace. Engine-resolved file actions run against staged output, then artifacts are applied to that isolated workspace, then final actions run from the generated destination.

```text
dryv pack test . --no-actions
```

skips action execution while preserving planning/rendering proof.

## Author/Compiler validation

The Engine validates author manifests through `POST /v1/developer/author/validate`. It checks plugin/compiler identity, versions, package declarations, language/extensions, Authoring Protocol and Runtime IR compatibility, execution framing and capability declarations. The result describes validated facts; the Engine does not resolve host executables or install packages.

`POST /v1/developer/author/test/{session_id}/{build_id}` compares a completed authored build with Engine-owned canonical meaning. Source capture and compiler execution still use ordinary authoring ingestion. See the [Engine implementation reference](../engine/implementation.md) for ownership and the actual runtime under `source/engine/python/engine/src/dryv/engine/modules/authoring/developer_runtime.py`.

Python/TypeScript author and compiler packages have their own tests and consumer fixtures. Run `bun run source author python test` or `bun run source compiler typescript test` to exercise the selected component. These commands are repository checks, not additional public developer CLI verbs.

## Template Server development

Use renderer package tests to verify analysis, strict snapshot rendering, discovery and transport failures. For example, `bun run source jinja test` runs the Jinja suite. Current renderer contracts are described in [template analysis](../templates/analysis-protocol.md).

The starter CLI's `server inspect`, `server validate` and `server doctor` inspect project/manifest wiring and runtime readiness; `server setup` writes explicit project settings. `server doctor --launch` may start a project-declared Template Server command after workspace trust. It does not launch arbitrary API-server entries. See [server manifests](../engine/servers.md).

## Unified check and diagnostics

`dryv check [path]` accepts an artifact directory or the explicit filenames `dryv.yaml`, `dryv.pack.yaml` and `dryv.server.yaml`. Its artifact kinds are `project`, `pack` and `server`. Ambiguous directories require `--artifact`.

Machine results keep the original validator diagnostics and additionally expose normalized developer diagnostic evidence: artifact kind, workflow ID, document/structure/semantic/runtime layer, source location when available, related-resource slot, message and optional remediation slot. The normalizer does not reinterpret Runtime IR meaning.

## Init

`pack init` creates a minimal explicit `dryv.pack/v1alpha1` skeleton and may create a neutral starter selection/template.

## Machine parity

The listed pack/server commands expose `--json` and `--no-input`. Their actual command parity entries are in `source/cli/src/cli/parity.ts`.

Machine results use `dryv.cli.result/v1alpha1`. Future editor/MCP clients should invoke these same workflow/application contracts rather than rebuilding validation logic or scraping terminal output.

## Boundaries

- Runtime IR remains the only semantic authority.
- Pack developer tests use Engine-owned canonical IR by default.
- The Engine sees only virtual workspaces and never reads the host filesystem.
- The Client owns local file collection, executable lookup, process execution and temporary output.
- Template Servers analyse/render only their own syntax.
- Author compilers emit the Authoring Protocol; they do not serialize Runtime IR.
- Developer workflows do not weaken workspace trust or process-execution boundaries.
