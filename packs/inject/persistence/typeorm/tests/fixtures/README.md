# Use-case conformance

`contract.py` is a small authored contract with one read of every kind the TypeORM use cases render
(filters, text match, offset and keyset paging, `most`, one-row failure, grouped and distinct
reads, dynamic sort/search/select, and a policy-scoped read). `run.sh` generates against it,
typechecks the output with `tsc` and runs `behavior.spec.ts` against pg-mem. It needs the network
for the npm packages, so it is not part of `bun run check`; run it after changing the use-case
template.
