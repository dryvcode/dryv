---
{id: GOAL-GRP-E46B20041A6E,name: Python namespace and typed authoring replacement goal,type: documentation,extra: {created_at: 2026-12-08T15:15:17.792Z,group: GRP-E46B20041A6E}}
---

# Python namespace and authoring replacement

## Goal

Make the Python product packages share a native dryv namespace, then replace the Python author and compiler public source API with the reviewed strongly typed design. Keep the author dependency-free, preserve canonical Runtime IR as the semantic authority, and make domain imports and the simple dryv facade use the same implementation. This work has already established a tested preview baseline and committed the independently verified namespace migration. The remaining implementation must complete supported capability coverage rather than equating a passing regression suite with complete SDK parity.

Success requires isolated wheel installations, positive and deliberately invalid mypy and Pyright consumers, real subprocess compilation and Engine validation, independent semantic comparisons, accurate documentation and separate signed commits on develop. No push, publication, merge, compatibility aliases or IR extension is authorized. Existing unrelated editor and task workspace changes must remain intact.
