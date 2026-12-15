import {
  dryv,
  field,
  operation,
  projection,
  property,
  schema,
  transactionQuery,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "projectionflow" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({ Text: property.string() });
const source = domain.schemas({ Item: schema({ name: field(values.Text) }) });
const models = domain.schemas({
  Selected: schema({}).projection(
    projection(source.Item).purpose("custom").pick("name"),
  ),
});
const operations = domain.operations({
  Echo: operation()
    .input(models.Selected)
    .output(models.Selected)
    .effects({ reads: ["main"], transaction: "participant" }),
});
domain.queries({
  Forward: transactionQuery({ store: "main" })
    .input(models.Selected)
    .output(models.Selected)
    .steps((tx) => tx.call("echo", operations.Echo, tx.input)),
});
export default dryv
  .app({ name: "projectionflow" })
  .groups(domain)
  .stores({ main: {} })
  .provides(operations.Echo)
  .accessStore("main");
