---
{
  id: DOC-GUIDE-SYSTEMS-README,
  name: "Systems",
  type: documentation,
  extra: { status: stable, updated: 2026-09-25 },
}
---

# Systems

Dryv is documented by **architectural system**. A system is a stable role with fixed responsibilities. Each page has the same shape: purpose, owns, never, implementations, capabilities, failure behaviour and commands.

```text
System          ← stable role                    e.g. Template Server
Implementation  ← buildable realisation of it    e.g. Jinja, Handlebars
Capability      ← what an implementation offers  e.g. analysis, strict render
```

A new language, renderer, editor or deployment shape adds an **implementation**, never a new system. Capabilities can differ between implementations of the same system.

| System          | Page                                     | Current implementations                                        |
| --------------- | ---------------------------------------- | -------------------------------------------------------------- |
| Client          | [client.md](client.md)                   | `source/apps/cli`, `source/apps/vscode`                        |
| API             | [api.md](api.md)                         | `source/engine/python/api`                                     |
| Engine          | [engine.md](engine.md)                   | `source/engine/python/engine`                                  |
| Author          | [author.md](author.md)                   | `source/plugins/authoring/{python,typescript}/author`          |
| Compiler        | [compiler.md](compiler.md)               | `source/plugins/authoring/{python,typescript}/compiler`        |
| Template Server | [template-server.md](template-server.md) | `source/plugins/templating/{jinja,handlebars,liquid,mustache}` |

Protocols, loaders, planners, adapters and Runtime IR are _parts of_ an owning system. They don't get their own system pages.
