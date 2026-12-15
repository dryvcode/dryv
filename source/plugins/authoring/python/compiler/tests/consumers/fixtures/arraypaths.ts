import {
  dryv,
  expression,
  field,
  operation,
  operationStep,
  port,
  property,
  schema,
  transactionQuery,
  workflow,
  WorkflowValueSource,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "arraypaths" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({ Text: property.string() });
const items = domain.schemas({ Item: schema({ title: field(values.Text) }) });
const models = domain.schemas({
  Request: schema({
    items: field(items.Item).array({ min: 2 }),
    titles: field(values.Text).array({ min: 1 }),
  }),
  Response: schema({ title: field(values.Text) }),
});
const rules = domain.expressions({ TitleOf: expression.context("title") });
domain.queries({
  Second: transactionQuery({ store: "main" })
    .input(models.Request)
    .output(models.Response)
    .steps((tx) => ({
      title: tx.evaluate(
        "title",
        rules.TitleOf,
        { title: tx.input.items[1].title },
        values.Text,
      ),
    })),
});
const operations = domain.operations({
  Forward: operation().input({ title: values.Text }).output(values.Text),
});
const flow = workflow()
  .inputs(port("request", models.Request))
  .outputs(port("title", values.Text));
const title = new WorkflowValueSource<string>(() =>
  flow.input(0).at("items", "1", "title").toState(),
);
const forward = operationStep(operations.Forward).input(0, title);
flow.steps({ forward }).start("forward").bindOutput(0, forward.output(0));
const flows = domain.workflows({ Pick: flow });
export default dryv
  .app({ name: "arraypaths" })
  .groups(domain)
  .stores({ main: { execution: { namespace: "arraypaths_execution" } } })
  .provides(operations.Forward)
  .accessStore("main", { write: true })
  .execution("main", flows.Pick);
