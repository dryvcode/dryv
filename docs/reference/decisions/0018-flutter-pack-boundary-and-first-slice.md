---
{
  id: DOC-REFERENCE-DECISIONS-0018-FLUTTER-PACK-BOUNDARY-AND-FIRST-SLICE,
  name: "0018: Flutter application pack boundary and first slice",
  type: documentation,
  extra: { status: locked, updated: 2026-11-04 },
}
---

# 0018: Flutter application pack boundary and first slice

**Context.** Decision [0017](0017-portable-ui-navigation-and-theme.md) approves the portable View/Part intent, Application-owned destinations/transitions and semantic Theme contract. The maintained [cross-target proof](../../../source/engine/python/engine/tests/fixtures/interaction/README.md) contains Flutter source that maps those ideas to Flutter widgets, but it is research-only. The production Dart client pack covers HTTP operations and models; no Flutter application pack exists. Existing generation context exposes Operation HTTP paths and bindings, View Parts/presentations, Application destinations/transitions and resolved Theme values.

**Decision.** The first production Flutter pack is a target pack. It consumes canonical Runtime IR meaning and owns Flutter project files, route names, widgets, `ThemeData`, transport setup, responsive/adaptive choices, accessibility APIs and client-side mode observation. It may reuse generated Dart models/client behavior where that produces a clear typed interface. It must not add widget names, route strings, breakpoints or Flutter APIs to Runtime IR.

The first maintained journey covers the Core users example: destination navigation; list presentation; create/update collection flows; generated HTTP client bindings for path, body and query inputs; generated Theme roles with light/dark color-scheme mapping; and developer-owned scaffold files. Interaction states may use pack defaults when runtime state is not modeled. Data persistence remains server/application-owned.

**Exclusions.** This decision does not change the Next.js Core gate, add a universal component registry, claim production persistence, or approve new Runtime IR concepts. High-contrast/density fidelity, complex nested navigation, arbitrary user interface composition and component primitives remain future pack work unless implemented from already-approved semantics. If implementation proves a language-neutral meaning gap, record cross-target evidence and decide it separately before changing Runtime IR.

**Consequences.** A design task defines and validates the scope; the pack is implemented after that design task. Capability maturity may advance to Tested after automated Flutter project checks and to Demonstrated only after a maintained generated-app journey runs successfully. Flutter SDK/toolchain evidence must include the observed version and actual commands; source formatting alone is not a demonstration.
