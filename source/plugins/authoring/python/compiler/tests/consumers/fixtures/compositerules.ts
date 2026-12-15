import { dryv, expression, field, property } from "@dryvcode/author";
const domain = dryv.group({ name: "compositerules" });
const values = domain.properties({ Text: property.string() });
const rules = domain.expressions({ Valid: expression.value(true) });
domain.properties({
  Address: property
    .composite({ street: field(values.Text) })
    .invariants(rules.Valid),
});
export default dryv.app({ name: "compositerules" }).groups(domain);
