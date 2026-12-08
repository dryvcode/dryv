---
{
  id: DOC-REFERENCE-GENERAL-DEVELOPER-ARTIFACTS,
  name: "Developer artifact workflows",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-10-06,
      code:
        [
          source/apps/cli/src/cli/developer-artifacts.ts,
          source/apps/cli/src/developer/packs.ts,
          source/apps/cli/src/developer/authors.ts,
          source/apps/cli/src/workspace/template-server.ts,
          source/apps/cli/src/diagnostics/developer.ts,
          source/engine/python/engine/src/dryv/engine/contracts/engine/developer.py,
          source/engine/python/engine/src/dryv/engine/modules/generation/packs/developer.py,
          source/engine/python/engine/src/dryv/engine/modules/authoring/developer.py,
        ],
    },
}
---

# Developer artifact workflows

Dryv provides first-class development harnesses for pack and Author/Compiler plugins. These workflows use the same Client → API → Engine contracts as normal Dryv operations; they are not terminal-only validation scripts.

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

## Author/Compiler workflows

```text
dryv author init [path]
dryv author inspect [path]
dryv author validate [path]
dryv author doctor [path]
dryv author test [path]
```

An Author plugin is the combination of:

```text
dryv.author.yaml
author package
compiler package
compiler executable
Authoring Protocol behavior
```

### Author validation

The Engine validates the complete author manifest, including:

- manifest version and plugin version;
- language and extensions;
- author package ecosystem/name/version support;
- compiler ecosystem/name/version/executable and author compatibility;
- `dryv.authoring/v1alpha1` compatibility;
- `dryv.ir/v1alpha1` emission compatibility;
- execution transport/framing;
- project-runtime requirement/discovery;
- streaming, batching and source-location capability declarations.

The Client then verifies local npm/PyPI package metadata and compiler executable declarations against those Engine-owned manifest facts.

`author inspect` presents the same facts without launching the compiler.

### Author doctor

Doctor resolves the compiler from project-local package environments or PATH, checks its reported version and performs the Authoring Protocol `provider-hello` handshake.

It verifies that the live compiler agrees with the manifest on:

- compiler identity/version;
- Authoring Protocol compatibility;
- Runtime IR compatibility;
- author version compatibility.

Because doctor launches contributor-controlled code, normal workspace trust applies.

### Author test

Dryv owns the expected semantic outcome. The plugin author supplies only a language-native conformance fixture.

By default the CLI looks for:

```text
fixtures/complete<language-extension>
```

or the caller may provide an explicit fixture entrypoint.

The flow is:

```text
language-native fixture
    ↓
real compiler process
    ↓
Authoring Protocol stream
    ↓
API ingestion
    ↓
Canonical Runtime IR
    ↓
Engine semantic digest comparison
    ↓
Engine-owned complete canonical scenario
```

The compiler is therefore proved through the same protocol used by a real project. It does not get a separate test-only semantic contract.

## Template Server workflows

```text
dryv template-server init [path]
dryv template-server inspect [path]
dryv template-server validate [path]
dryv template-server doctor [path]
dryv template-server test [path]
```

`validate` checks only manifest/static wiring. `doctor` checks live discovery identity, readiness, `dryv.templates/v1alpha1`, analysis support, strict snapshot rendering and hermetic rendering. `test` goes further through the real Template Server protocol: session creation, WebSocket attachment, template upload/render, deterministic analysis, strict snapshot render identity, missing-context failure and deterministic rendering.

Contributor-controlled launch commands are never implicit. `doctor --launch` and `test --launch` may start an unreachable command only when that command is explicitly declared on the `TEMPLATE_SERVER` entry and normal workspace trust permits process execution. Dryv stops only the process it started.

Template filename extensions remain pack-owned renderer requirements; they are not duplicated as Template Server discovery semantics.

## Unified check and diagnostics

`dryv check [path]` accepts either an artifact directory or the explicit filenames `dryv.yaml`, `dryv.pack.yaml`, `dryv.author.yaml` and `dryv.server.yaml`. Ambiguous directories require `--artifact`.

Machine results keep the original validator diagnostics and additionally expose normalized developer diagnostic evidence: artifact kind, workflow ID, document/structure/semantic/runtime layer, source location when available, related-resource slot, message and optional remediation slot. The normalizer does not reinterpret Runtime IR meaning.

## Init

`pack init` creates a minimal explicit `dryv.pack/v1alpha1` skeleton and may create a neutral starter selection/template.

`author init` creates `dryv.author.yaml`, author/compiler package boundaries and a fixture guide. It never invents application semantics.

## Machine parity

Every developer command has `--json` and `--no-input` support and is registered in the stable CLI parity table.

Machine results use `dryv.cli.result/v1alpha1`. Future editor/MCP clients should invoke these same workflow/application contracts rather than rebuilding validation logic or scraping terminal output.

## Boundaries

- Runtime IR remains the only semantic authority.
- Pack developer tests use Engine-owned canonical IR by default.
- The Engine sees only virtual workspaces and never reads the host filesystem.
- The Client owns local file collection, executable lookup, process execution and temporary output.
- Template Servers analyse/render only their own syntax.
- Author compilers emit the Authoring Protocol; they do not serialize Runtime IR.
- Developer workflows do not weaken workspace trust or process-execution boundaries.
