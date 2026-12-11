import {
  dryv,
  field,
  property,
  projection,
  schema,
  storage,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "parity" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Id: property.string.uuid(),
  Title: property.string().length({ min: 1, max: 200 }),
});
const models = domain.schemas({
  Note: schema({
    id: field(values.Id).system(),
    title: field(values.Title).default("Untitled"),
    parent_id: field(values.Id).nullable(),
  })
    .role("entity")
    .facets({ storage: storage("notes").store("main").primaryKey("id") }),
});
domain.schemas({
  Summary: schema({}).projection(
    projection(models.Note).read().pick("title").rename({ title: "label" }),
  ),
});
export default dryv.app({ name: "parity" }).groups(domain).stores({ main: {} });
