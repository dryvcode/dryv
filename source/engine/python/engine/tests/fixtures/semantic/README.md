# Semantic proof fixtures

These files are small proof inputs for Tasks 01–08. They are canonical Runtime IR documents, not a second semantic format.

`catalog.yaml` classifies each case and records the behavior it covers. `existing` cases protect implemented behavior, `negative` cases protect stable diagnostics, and future behavior must be marked `proposed` until its implementation lands.

The fixture harness validates the catalog, loads every document through typed Runtime IR contracts, checks expected diagnostics, and proves semantic digests are independent of mapping insertion order.
