import {
  dryv,
  failure,
  field,
  operation,
  policy,
  property,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";
const group = dryv
  .group({ name: "readbinding" })
  .facets({ storage: { store: "main" } });
const values = group.properties({ Text: property.string() });
const models = group.schemas({
  Item: schema({ name: field(values.Text), workspace: field(values.Text) })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("name") }),
});
const policies = group.policies({
  Member: policy().provides({ workspace: values.Text }),
});
const failures = group.failures({ Missing: failure("ITEM_MISSING") });
const queries = group.queries({
  ByName: readQuery
    .from(models.Item)
    .params({ name: values.Text, workspace: values.Text })
    .where((row, args) => [
      row.fields.name.eq(args.name),
      row.fields.workspace.eq(args.workspace),
    ])
    .select((row) => ({
      name: row.fields.name,
      workspace: row.fields.workspace,
    }))
    .zeroOrOne(),
});
const results = group.schemas({ ItemResult: schema.fromQuery(queries.ByName) });
const read = operation()
  .input({ name: values.Text })
  .output(results.ItemResult)
  .requires(policies.Member)
  .failures(failures.Missing);
read.query(queries.ByName, ({ input }) => ({
  parameters: {
    name: input.name,
    workspace: { policy: policies.Member, name: "workspace" },
  },
  missing: failures.Missing,
}));
const operations = group.feature("Reads").operations({ Get: read });
export default dryv
  .app({ name: "readbinding" })
  .groups(group)
  .stores({ main: {} })
  .provides(operations.Get)
  .accessStore("main");
