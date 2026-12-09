import {
  dryv,
  field,
  property,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";

const group = dryv
  .group({ name: "reporting" })
  .facets({ storage: { store: "main" } });
const values = group.properties({
  Text: property.string(),
  Count: property.number.integer(),
});
const models = group.schemas({
  Item: schema({ name: field(values.Text) })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("name") }),
});
const query = readQuery
  .from(models.Item)
  .params({ name: values.Text, limit: values.Count, offset: values.Count })
  .where((row, args) => [row.fields.name.eq(args.name)])
  .select((row) => ({ name: row.fields.name }))
  .orderBy((row) => [row.fields.name.order("asc")])
  .page((args) => ({ limit: args.limit, offset: args.offset, maxLimit: 100 }));
group.queries({ Items: query });
export default dryv
  .app({ name: "reporting" })
  .groups(group)
  .stores({ main: {} });
