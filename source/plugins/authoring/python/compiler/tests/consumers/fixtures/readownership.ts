import {
  dryv,
  expression,
  field,
  property,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "readownership" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Id: property.string.uuid(),
  Number: property.number.integer(),
});
const bases = domain.schemas({
  Base: schema({
    id: field(values.Id),
    amount: field(values.Number),
  }).abstract(),
});
const models = domain.schemas({
  Item: schema({})
    .extends(bases.Base)
    .role("entity")
    .facets({ storage: storage("items").primaryKey("id") }),
});
const rules = domain.expressions({
  Score: expression.context("record", "amount"),
  Positive: expression.greaterThan(
    expression.context("record", "amount"),
    expression.value(0),
  ),
});
domain.queries({
  Items: readQuery
    .from(models.Item)
  .most(100)
    .select((row) => ({
      id: row.fields.id,
      score: row.compute(rules.Score, values.Number),
    }))
    .rules(rules.Positive),
});
export default dryv
  .app({ name: "readownership" })
  .groups(domain)
  .stores({ main: {} });
