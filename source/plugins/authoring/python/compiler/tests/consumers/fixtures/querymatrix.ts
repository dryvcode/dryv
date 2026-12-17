import {
  allOf,
  anyOf,
  dryv,
  field,
  not,
  property,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "querymatrix" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Id: property.string.uuid(),
  Text: property.string(),
  Count: property.number.integer(),
  Flag: property.boolean(),
  Date: property.temporal.date(),
  State: property.enum({ OPEN: "open", CLOSED: "closed" }),
});
const models = domain.schemas({
  Item: schema({
    id: field(values.Id),
    title: field(values.Text),
    score: field(values.Count).nullable(),
    active: field(values.Flag),
    created: field(values.Date),
    state: field(values.State),
  })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("id") }),
});
const params = {
  id: values.Id,
  title: { value: values.Text, optional: true as const },
  score: values.Count,
  active: values.Flag,
  created: values.Date,
};
domain.queries({
  Compared: readQuery
    .from(models.Item)
    .most(100)
    .params(params)
    .select((row) => ({ id: row.fields.id, title: row.fields.title }))
    .where((row, args) => [
      row.fields.title.compare("starts-with", args.title),
      row.fields.score.compare("less-than", args.score),
      row.fields.score.compare("less-than-or-equal", args.score),
      row.fields.score.compare("greater-than", args.score),
      row.fields.score.compare("greater-than-or-equal", args.score),
      row.fields.active.eq(args.active),
      row.fields.created.compare("greater-than", args.created),
      row.fields.score.isNull(false),
      row.fields.state.eqValue("open"),
    ]),
  Conditioned: readQuery
    .from(models.Item)
    .most(100)
    .params(params)
    .select((row) => ({ id: row.fields.id }))
    .where((row, args) => [
      anyOf(
        allOf(
          row.fields.title.contains(args.title),
          row.fields.title.ends(args.title),
        ),
        not(row.fields.score.notEqual(args.score)),
      ),
    ]),
  ById: readQuery
    .from(models.Item)
    .params(params)
    .select((row) => ({ id: row.fields.id }))
    .where((row, args) => [row.fields.id.eq(args.id)])
    .zeroOrOne(),
});
export default dryv
  .app({ name: "querymatrix" })
  .groups(domain)
  .stores({ main: {} });
