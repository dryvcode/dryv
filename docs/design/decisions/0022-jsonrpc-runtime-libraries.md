# 0022: Hand-written JSON-RPC runtimes beside the packs

Status: accepted.

**Context.** The JSON-RPC packs generate contract-specific clients, servers and CLIs. Framing, correlation, the handshake, cancellation, limits and Event resume are the same for every contract and are hard to get right in templates.

**Decision.** This repository carries that behaviour as ordinary libraries in `source/runtime/jsonrpc`, one for Rust and one for TypeScript, checked against shared protocol transcripts. Generated code depends on them. The Engine, authoring SDKs and Runtime IR do not.

**Consequences.**

- Dryv ships code that some generated output needs, not only the generator. A project using these packs must supply the runtime, for example as a vendored path.
- A pack for another protocol or language does not inherit this behaviour. It needs its own runtime or must generate it.
- Behaviour that exists only in the runtime, such as Event scopes and session limits, is not contract meaning. Another target cannot derive it from the same source. If it must be portable, it first has to be approved as Runtime IR meaning ([0001](0001-runtime-ir-is-sole-authority.md)).
- The protocol is documented in the [RPC reference](../../documentation/reference/protocols/rpc.md). Changes to it must keep both runtimes and the transcripts in agreement.
