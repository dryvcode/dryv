---
{
  id: DOC-REFERENCE-DECISIONS-README,
  name: "Decisions",
  type: documentation,
  extra: { status: stable, updated: 2026-09-25 },
}
---

# Decisions

Short, numbered records of _why_ Dryv is shaped the way it is. Name files `NNNN-short-title.md` and never renumber them. When a decision is replaced, mark it `status: superseded` and link to its replacement.

| #                                                     | Decision                                             |
| ----------------------------------------------------- | ---------------------------------------------------- |
| [0001](0001-runtime-ir-is-sole-authority.md)          | Runtime IR is the only semantic authority            |
| [0002](0002-typed-contract-families.md)               | Typed contracts in separate families                 |
| [0003](0003-evolve-v1alpha1-in-place.md)              | Evolve `v1alpha1` in place                           |
| [0004](0004-center-out-design.md)                     | Design generation center-out                         |
| [0005](0005-demand-driven-context.md)                 | Demand-driven template context                       |
| [0006](0006-selection-membership-vs-scope.md)         | Filters decide membership; scope decides cardinality |
| [0007](0007-plan-before-render.md)                    | Plan everything before rendering                     |
| [0008](0008-ownership-over-root-registries.md)        | Meaning lives with its owner                         |
| [0009](0009-canonical-naming-domains.md)              | Four naming domains                                  |
| [0010](0010-authority-boundaries.md)                  | Machine authority belongs to the Client              |
| [0011](0011-declaration-owned-feature-membership.md)  | Declarations name their owner                        |
| [0012](0012-facets-tags-roles-port-names.md)          | Operation facets, universal tags, roles, named ports |
| [0013](0013-built-in-author-backends.md)              | Built-in authoring backends                          |
| [0014](0014-pack-composition-slots.md)                | Pack composition through capability slots            |
| [0016](0016-single-v1-line-with-tiers.md)             | Superseded by 0003                                   |
| [0017](0017-portable-ui-navigation-and-theme.md)      | Minimum portable UI, navigation and theme vocabulary |
| [0018](0018-flutter-pack-boundary-and-first-slice.md) | Flutter application pack boundary and first slice    |

- [0021: Python authoring design preview](0021-python-authoring-design.md): schema classes, typed builders, vocabulary, and a runnable collaboration example (draft).
