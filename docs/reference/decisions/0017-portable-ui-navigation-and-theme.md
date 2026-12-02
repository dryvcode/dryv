---
{
  id: DOC-REFERENCE-DECISIONS-0017-PORTABLE-UI-NAVIGATION-AND-THEME,
  name: "0017: Minimum portable UI, navigation and theme vocabulary",
  type: documentation,
  extra: { status: locked, updated: 2026-11-03 },
}
---

# 0017: Minimum portable UI, navigation and theme vocabulary

**Context.** The maintained Next.js, Flutter and SwiftUI proof showed that existing Views and Parts can derive ordinary controls, but cannot preserve tabular intent, overlay flow, destinations, transitions, action emphasis or a shared semantic theme. It also showed that device names, framework widgets and fixed layout breakpoints are target decisions. The proof and its guess log are research evidence; this record approves only the minimum vocabulary below.

**Decision.** Runtime IR gains three small, language-neutral additions. They evolve the existing `v1alpha1` contracts in place.

## Interaction intent

Existing `present`, `collect` and `invoke` Parts remain the semantic structure. Optional intent refines only choices that change interaction meaning:

- a present Part may declare `collection: list | table`; absence lets the pack choose;
- a collect Part may declare `flow: inline | overlay | destination`; `overlay` describes interruption/focus behavior, not a dialog widget;
- an invoke Part may declare `emphasis: normal | primary | danger`; this is action importance, not color or button styling;
- a View Presentation may declare `layout: flow | master-detail` and `peers` as View references. `master-detail` requires at least one peer; available space and the concrete split representation remain pack/runtime-environment decisions.

Loading, empty, validation-error, operation-error and success conditions are not new declarations in this slice. They are derivable from operation execution and values; packs own their representation. A future proof must show missing durable behavior before feedback vocabulary is added.

## Navigation

Navigation belongs to an Application because destinations and flow compose Views for one application:

- `destinations` is a named map. Each destination references one View and may select one of that View's presentations;
- `transitions` is a named map with `from`, `to`, optional triggering Operation and `kind: replace | overlay`;
- destination and transition names are semantic identifiers, not URLs, route strings or file paths;
- every destination View must be reachable through one of the Application's Surfaces, transition endpoints must exist in the same Application, and an `overlay` transition must target a collect flow that permits overlay presentation;
- packs choose routes, navigation stacks, tabs, rails, sidebars, bottom navigation, history APIs and adaptive thresholds.

Navigation is not inferred from Events and does not reintroduce the removed Event-driven View transition model.

## Theme

Theme is an independent canonical declaration because it has reusable identity and is consumed across targets. `DryvIR.themes` contains named Themes, and an Application may select one Theme. Surface-specific overrides are deferred until a proof requires them.

A Theme contains:

- a flat, named `tokens` map using a typed DTCG-compatible subset: `color`, `dimension`, `font-family`, `font-weight`, `duration`, `cubic-bezier`, `number` and `shadow`;
- a closed `roles` map whose keys are `content.primary`, `content.inverse`, `surface.background`, `surface.elevated`, `action.primary`, `action.danger`, `border.default` and `focus.indicator`; each role references a local token of the required type;
- optional named `modes`. A mode selects any combination of `color_scheme: light | dark`, `contrast: standard | more` and `density: comfortable | compact`, and overrides roles. Selector combinations must be unique;
- optional semantic metadata and normal Group ownership.

Token aliases resolve only within the Theme, must be acyclic and type-compatible, and are fully resolved in Engine context before packs render. Dimensions retain a numeric value plus `px | rem`; durations retain milliseconds; target conversion and fidelity are pack concerns. Runtime color-scheme, contrast and density selection is target-environment behavior. Foundation token names are authored identifiers; semantic role keys and mode selectors are controlled vocabulary.

Themes do not contain CSS variables, utility classes, widgets, component trees, routes, breakpoints or target APIs. A token source may contain extra foundation tokens, but only typed values and approved semantic roles enter canonical meaning.

## Explicit rejections and deferrals

- `button`, `input`, `checkbox`, `card`, `toast`, `navbar`, `sidebar`, `rail`, `drawer`, `ThemeData`, CSS and SwiftUI modifiers remain pack representations.
- Fixed canonical breakpoints and device classes are rejected. Packs adapt from available space and capabilities.
- A generic component registry and per-Part token overrides are rejected for the Core slice.
- Dedicated feedback declarations, surface theme overrides, arbitrary role names, gradients and component primitives are Later work that requires new evidence.

**Consequences.** The Engine owns contracts, validation, inspection and resolved context. TypeScript and Python Authors expose equivalent helpers and compilers lower them without choosing routes, widgets or files. Packs can deterministically generate idiomatic targets from the same interaction and theme meaning while retaining freedom over representation.
