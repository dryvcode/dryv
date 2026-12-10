# 0007: Plan everything before rendering

**Context.** Discovering symbols or imports by parsing rendered code ties Dryv to target languages and makes output order-dependent.

**Decision.** Every file path, symbol, generated dependency and export is planned from the pack and IR before any template runs. Declared `output.symbol(s)` are the only authority for symbols. Rendered code is never parsed. Collisions (exact or case-folded) are errors. There's no last-writer-wins.

**Consequences.** A symbol-bearing invocation must own exactly one file. Import cycles between generated files are allowed; ambiguity isn't. See [artifact graph](../../documentation/reference/engine/artifact-graph.md).
