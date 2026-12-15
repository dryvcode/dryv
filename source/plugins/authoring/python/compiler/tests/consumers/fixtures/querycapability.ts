import { dryv, field, property, schema } from "@dryvcode/author";
const group = dryv.group({ name: "querycapability" });
const values = group.properties({
  Text: property.string(),
  Number: property.number.integer(),
  Flag: property.boolean(),
});
group.schemas({
  Item: schema({
    name: field(values.Text).query({
      filter: ["startsWith"],
      sort: true,
      search: true,
    }),
    amount: field(values.Number).query({ filter: "*", sort: true }),
    enabled: field(values.Flag).query({ filter: "*" }),
    optional: field(values.Text).nullable().optional().query({ filter: "*" }),
  }),
});
export default dryv.app({ name: "querycapability" }).groups(group);
