import {
  dryv,
  field,
  operation,
  property,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";

const group = dryv
  .group({ name: "search" })
  .facets({ storage: { store: "main" } });
const values = group.properties({
  Text: property.string(),
  Count: property.number.integer(),
  Sort: property.enum({ RELEVANCE: "relevance", NAME: "name" }),
});
const models = group.schemas({
  Item: schema({
    id: field(values.Text),
    title: field(values.Text),
    body: field(values.Text),
    kind: field(values.Text),
  })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("id") }),
  Search: schema({
    q: field(values.Text).optional(),
    sort: field(values.Sort),
    limit: field(values.Count),
    after: field(values.Text).optional(),
  }),
});
const queries = group.queries({
  Find: readQuery
    .from(models.Item)
    .input(models.Search)
    .select((row) => ({ id: row.fields.id, title: row.fields.title }))
    .fullText((row, args) => ({
      parameter: args.q,
      fields: [row.fields.title, row.fields.body],
      facets: { kinds: row.fields.kind },
      sort: args.sort,
      orders: {
        relevance: row.relevance(),
        name: row.fields.title.order("asc"),
      },
    }))
    .keyset((args) => ({ limit: args.limit, after: args.after, maxLimit: 50 })),
});
const hits = group.schemas({
  Hit: schema.fromQuery(queries.Find),
  Bucket: schema({ value: field(values.Text), count: field(values.Count) }),
});
const counts = group.schemas({
  Facets: schema({ kinds: field(hits.Bucket).array() }),
});
const results = group.schemas({
  Results: schema({
    rows: field(hits.Hit).array(),
    total: field(values.Count),
    next: field(values.Text).optional(),
    counts: field(counts.Facets),
  }),
});
const reads = group.feature("Reads").operations({
  SearchItems: operation()
    .input(models.Search)
    .output(results.Results)
    .queryFromInput(queries.Find, {
      envelope: {
        rows: "rows",
        total: "total",
        next: "next",
        counts: "facets",
      },
    }),
});
export default dryv
  .app({ name: "search" })
  .groups(group)
  .stores({ main: {} })
  .provides(reads.SearchItems)
  .accessStore("main");
