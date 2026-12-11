# From authored meaning to running behavior

Authoring declares meaning. The compiler lowers it into canonical Runtime IR, which the Engine accepts and validates. Usage connects sources and packs to destinations. Packs describe selection and representation; the Engine plans paths and dependencies, asks renderers to render explicit context, then returns artifacts. The Client applies output and executes approved local actions.

```mermaid
flowchart LR
  accTitle: Dryv generation ownership
  accDescr: Authoring compiles to Runtime IR. The Engine validates, selects and plans before a template server renders. The client applies output and runs actions.
  A[Author declarations] --> C[Compiler]
  C --> I[Canonical Runtime IR]
  I --> E[Engine validation and planning]
  P[Usage and packs] --> E
  E --> T[Template Server]
  T --> O[Artifacts and evidence]
  O --> U[Client applies and runs actions]
```

The diagram describes ownership rather than granting the Engine host access. The Engine operates on supplied workspace data; the Client reads files, launches providers and writes output. Template Servers interpret their syntax, not IR semantics or workspace paths.

## Three different kinds of implementation

| Part             | Example                                                           | Responsibility                                                      |
| ---------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| Generated        | Todo's models, routers, SQLite schema and fetch client            | The backend/web packs implement a bounded representation            |
| Handwritten      | SQL queries, service methods, Store authorization and transaction | The application supplies business behavior and enforcement          |
| Declaration only | Store workflow, events and schedule                               | Meaning exists; these packs provide no executor, publisher or timer |

Canonical IR remains the sole semantic authority. Author source origins explain where a declaration came from; they do not become a competing model. Explicit IR export and checkpoints can transport accepted IR without changing that ownership.

## Planning, rendering and actions have separate failures

The Engine plans artifact identities and collisions before rendering. Analysis identifies which context a template needs; projection materializes those typed values. File actions transform staged generated content, and final actions can install dependencies or check the resulting project. A final action failure is not proof no files were written.

Determinism needs the same relevant inputs and tool behavior, not merely an unchanged source filename. The example checks compare clean output and repeat generation. Trace/explanation evidence helps distinguish semantic, configuration, template and workspace changes, within the evidence actually retained.

Begin with [first generation](../../tutorials/first-generation.md); consult [template context](context.md) for analysis and projection boundaries.
