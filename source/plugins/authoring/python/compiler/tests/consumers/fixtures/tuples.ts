import { dryv, field, property, schema } from "@dryvcode/author";

const group = dryv.group({ name: "tuples" });
const values = group.properties({
  Text: property.string(),
  Count: property.number.integer(),
});
group.properties({
  Single: property.tuple(values.Text),
  Pair: property.tuple(values.Text, values.Count),
  Larger: property.tuple(
    values.Text,
    values.Count,
    values.Text,
    values.Count,
    values.Text,
  ),
});
group.schemas({
  Batch: schema({
    ranged: field(values.Text).array({ min: 1, max: 5 }),
    pair: field(values.Text).array({ exact: 2 }),
  }),
});

export default dryv.app({ name: "tuples" }).groups(group);
