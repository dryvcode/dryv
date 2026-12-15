import {
  dryv,
  field,
  operation,
  property,
  schema,
  transactionQuery,
} from "@dryvcode/author";
const domain = dryv
  .group({ name: "arrayflow" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({ Text: property.string() });
const models = domain.schemas({
  Request: schema({ name: field(values.Text) }),
  Item: schema({ name: field(values.Text) }),
});
const batches = domain.schemas({
  Batch: schema({
    items: field(models.Item).array(),
    codes: field(values.Text).array(),
  }),
});
const operations = domain.operations({
  List: operation()
    .output(models.Item, { array: true })
    .effects({ reads: ["main"], transaction: "participant" }),
  Codes: operation()
    .output(values.Text, { array: true })
    .effects({ reads: ["main"], transaction: "participant" }),
});
domain.queries({
  Collect: transactionQuery({ store: "main" })
    .input(models.Request)
    .output(batches.Batch)
    .steps((tx) => ({
      items: tx.call("items", operations.List, {}),
      codes: tx.call("codes", operations.Codes, {}),
    })),
});
export default dryv
  .app({ name: "arrayflow" })
  .groups(domain)
  .stores({ main: {} })
  .provides(operations.List, operations.Codes)
  .accessStore("main");
