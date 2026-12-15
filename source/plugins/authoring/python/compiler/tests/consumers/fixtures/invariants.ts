import { dryv, expression, field, property, schema } from "@dryvcode/author";

const group = dryv.group({ name: "invariants" });
const values = group.properties({ Amount: property.number.integer() });
const rules = group.expressions({
  Positive: expression.greaterThan(
    expression.context("value", "quantity"),
    expression.value(0),
  ),
});
group.schemas({
  Item: schema({ quantity: field(values.Amount) }).invariant(
    "Positive",
    rules.Positive,
    { message: "Quantity must be positive" },
  ),
});
export default dryv.app({ name: "invariants" }).groups(group);
