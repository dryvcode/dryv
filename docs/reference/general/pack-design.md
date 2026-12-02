---
{
  id: DOC-REFERENCE-GENERAL-PACK-DESIGN,
  name: "Pack Design",
  type: documentation,
  extra: { status: draft, updated: 2026-10-04 },
}
---

# Pack Design

The [approved design record](../pack-design/README.md) preserves the locked
decisions and examples. This page describes the implemented contract only;
generated-unit composition and `dryv.lock` remain incomplete.

Pack manifests use `plugins`, scalar `layout` (`inject`, `package`, or
`project`), optional package and unit metadata, and typed generated-code
dependencies. Scaffold resources use the `.sf` suffix immediately before the
renderer suffix, for example `settings.json.sf.j2`.

Usage destinations are grouped by `ir` and `code`; code destinations select
reusable project actions from a top-level `actions` tree. Actions are typed
Engine data and are executed by clients. A `dryv.lock` implementation is still
pending; the existing `dryv.lock.yaml` bootstrap support is not a complete
reproducibility lock.

The Runtime IR remains the only semantic authority and all contracts remain in
the `v1alpha1` family.
