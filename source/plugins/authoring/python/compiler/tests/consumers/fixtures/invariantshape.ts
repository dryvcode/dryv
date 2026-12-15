import { dryv, expression, field, property, schema } from "@dryvcode/author";

const domain = dryv.group({ name: "invariant_shape" });
const values = domain.properties({
  Count: property.number.integer(),
  Text: property.string(),
});
domain.properties({
  Quantity: property.composite({ quantity: field(values.Count) }),
});
const rules = domain.expressions({
  QuantityPositive: expression.greaterThan(
    expression.context("value", "quantity"),
    expression.value(0),
  ),
});
domain.schemas({
  CartItem: schema({
    quantity: field(values.Count),
    label: field(values.Text),
  }).invariant("positive", rules.QuantityPositive),
  Request: schema({ quantity: field(values.Count) }).invariant(
    "positive",
    rules.QuantityPositive,
  ),
});
export default dryv.app({ name: "invariant_shape" }).groups(domain);
