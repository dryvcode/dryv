---
{
  id: DOC-GUIDE-VISION,
  name: "Vision",
  type: documentation,
  extra: { status: stable, updated: 2026-09-25 },
}
---

# Vision

Real software is verbose and specific to its runtime. Much of its _meaning_ doesn't change with the implementation. Dryv captures that meaning once, before anyone commits to the technical primitives used to implement it.

A `User`, a `CreateOrder` operation, an `OrderCreated` event or an `Authenticated` policy should mean the same thing whether it ends up in TypeScript, Python, Rust, a backend service, a CLI or a worker. Dryv describes the meaning. Template packs and custom code decide how that meaning becomes executable software.

## Principles

**Meaning before implementation.** An operation can declare what it receives, produces, requires and emits without a function body. A policy can declare what context it requires and provides without choosing middleware, JWTs or sessions. A declaration isn't incomplete just because its implementation lives elsewhere.

**Not a programming language.** Dryv never recreates `if`, loops, arbitrary functions or scripting. Expressions describe bounded, portable, evaluable meaning. Workflows describe semantic orchestration. Custom code stays necessary and expected.

**One semantic authority.** Canonical Runtime IR owns meaning. Authoring compiles into it, packs consume it, and nothing between them invents meaning of its own.

**Neutral, clear vocabulary.** Names describe software meaning, not one ecosystem's primitives. Each word has one meaning. For example, `operation` is behaviour, so expressions use `operator`. A new first-class concept needs its own semantic justification, not just a framework that happens to expose it.

**Small concepts that compose.** Prefer focused concepts over umbrella registries. Don't keep two permanent mechanisms that answer the same question. For example, authentication is a Policy that `provides user`, not a separate authentication system.

**Explicit, deterministic, explainable.** The same input, configuration and pack versions produce the same plan and output. Every generated file can be traced back to the authored meaning and pack decisions that caused it. Hidden generator conventions aren't acceptable.

**Readable by humans.** Canonical IR is read directly by people and AI agents. Implementation complexity stays inside the implementation when that keeps the IR clearer.

## Design check

Before you add a concept or change the architecture, ask:

- Is this software meaning, or an implementation detail?
- Is it stable across languages, frameworks and runtimes?
- Does an existing concept already own this meaning?
- Would it create a second mechanism for the same question?
- Is the vocabulary neutral, and free of conflicts with existing terms?
- Is Dryv turning into a programming language?
- Does it stay meaningful when the implementation is external?
- Can a pack **select exactly what it needs deterministically**, without guessing from names, tags or framework conventions?
- Is the canonical IR still readable by a human?

If an answer conflicts with these goals, stop and rethink the design before implementing it.
