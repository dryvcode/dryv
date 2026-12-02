import {
  readQuery,
  dryv,
  expression,
  context,
  failure,
  field,
  operation,
  property,
  schema,
  storage,
  transactionQuery,
  value,
} from "@dryvcode/author";

const geo = dryv
  .group({ name: "geo" })
  .facets({ storage: { namespace: "geo" } });
const p = geo.properties({
  Id: property.string.uuid(),
  Depth: property.number.integer(),
  Code: property.string(),
});
const m = geo.schemas({
  Level: schema({ id: field(p.Id), depth: field(p.Depth) })
    .role("entity")
    .facets({ storage: storage("levels").store("main").primaryKey("id") }),
  LevelKey: schema({ id: field(p.Id) }),
  GuardInput: schema({ levelId: field(p.Id) }),
});
const failures = geo.failures({ ShallowLevel: failure("shallow_level") });
const rules = geo.expressions({
  DepthIsPositive: expression.greaterThan(context("level", "depth"), value(0)),
});
const reads = geo.queries({
  DepthOf: readQuery
    .from(m.Level)
    .input(m.LevelKey)
    .where((row, args) => [row.fields.id.eq(args.id)])
    .select((row) => ({ depth: row.fields.depth }))
    .zeroOrOne(),
});
const outputs = geo.schemas({ LevelDepth: schema.fromQuery(reads.DepthOf) });
const ops = geo.operations({
  DepthOf: operation()
    .input(m.LevelKey)
    .output(outputs.LevelDepth)
    .queryFromInput(reads.DepthOf, { missing: failures.ShallowLevel })
    .failures(failures.ShallowLevel),
});
const guard = geo.queries({
  AreaGuard: transactionQuery({ store: "main" })
    .input(m.GuardInput)
    .output(m.GuardInput)
    .steps((tx) => {
      const level = tx.call("level", ops.DepthOf, { id: tx.input.levelId });
      tx.require(rules.DepthIsPositive, { level }, failures.ShallowLevel);
      return { levelId: tx.input.levelId };
    }),
});
geo.operations({
  GuardArea: operation()
    .input(m.GuardInput)
    .output(m.GuardInput)
    .query(guard.AreaGuard)
    .failures(failures.ShallowLevel),
});
export default dryv.app({ name: "spike" }).groups(geo).stores({ main: {} });
