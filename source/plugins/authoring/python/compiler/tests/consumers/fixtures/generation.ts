import {
  dryv,
  expression,
  field,
  property,
  schema,
  storage,
} from "@dryvcode/author";
const domain = dryv
  .group({ name: "generation" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Id: property.string.uuid(),
  Money: property.number.money({ precision: 18, scale: 2 }),
});
const bases = domain.schemas({
  Amounts: schema({
    id: field(values.Id),
    subtotal: field(values.Money),
  }).abstract(),
});
const rules = domain.expressions({
  Gross: expression.multiply(
    expression.context("value", "subtotal"),
    expression.value(1.5),
  ),
});
domain.schemas({
  Line: schema({ gross: field(values.Money).system().generated(rules.Gross) })
    .extends(bases.Amounts)
    .role("entity")
    .facets({ storage: storage("lines").primaryKey("id") }),
});
export default dryv
  .app({ name: "generation" })
  .groups(domain)
  .stores({ main: {} });
