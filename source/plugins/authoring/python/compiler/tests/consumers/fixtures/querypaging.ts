import {
  dryv,
  field,
  property,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";

const group = dryv
  .group({ name: "paging" })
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
  .params({
    names: { value: values.Text, optional: true, array: true },
    sort: { value: values.Text, optional: true },
    page: { value: values.Count, optional: true },
    size: { value: values.Count, optional: true },
  })
  .where((row, args) => [row.fields.name.in(args.names)])
  .select((row) => ({ name: row.fields.name }))
  .orderBy((row) => [row.fields.name.order("asc")])
  .pages((args) => ({
    page: args.page,
    size: args.size,
    maxSize: 100,
    defaultSize: 20,
  }))
  .dynamic((row, args) => ({
    sort: { parameter: args.sort, fields: [row.fields.name] },
  }));
group.queries({ Items: query });
export default dryv
  .app({ name: "paging" })
  .groups(group)
  .stores({ main: {} });
