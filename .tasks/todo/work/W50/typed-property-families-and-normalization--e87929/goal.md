---
{id: GOAL-GRP-A8C873E87929,name: Typed property families and normalization goal,type: documentation,extra: {created_at: 2026-12-09T03:08:02.521Z,group: GRP-A8C873E87929}}
---

# Typed property families

Implement the approved Python authoring design using a base value contract and derived alternatives. The user must be able to declare Name and Count as typed classes, refer to their base through Field(Name), and select an alternative through Field(Name.allowEmpty). Derived constraints must preserve unspecified bounds without mutating the base. Explicit normalization is canonical metadata rather than executable application validation. Success requires actual subprocess compilation, Engine validation, and generation-context visibility, with deterministic output and strict ownership checks. Both mypy and Pyright must verify correct consumer code and reject individually marked invalid declarations. Existing direct registration remains available. Work stays on develop with no commits, pushes, pack rewrites or Sourceit contract migration.
