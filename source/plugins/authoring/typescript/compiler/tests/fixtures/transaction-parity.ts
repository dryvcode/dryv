import {
  dryv,
  field,
  operation,
  property,
  schema,
  storage,
  mutation,
  assign,
  fromInput,
  transactionQuery,
  workflow,
  operationStep,
} from "@dryvcode/author";
const group = dryv.group({ name: "content" });
const props = group.properties({ Text: property.string() });
const models = group.schemas({
  Item: schema({ id: field(props.Text) })
    .role("entity")
    .facets({ storage: storage("items").store("main").primaryKey("id") }),
  Input: schema({ id: field(props.Text) }),
});
const create = operation()
  .role("create")
  .input({ id: props.Text })
  .mutation(({ input }) =>
    mutation
      .create(models.Item)
      .set(assign(models.Item.fields.id, fromInput(input.id))),
  );
const calls = group.operations({
  Create: create,
  Undo: operation().input({ id: props.Text }),
});
const query = transactionQuery({ store: "main" })
  .input(models.Input)
  .output(models.Input)
  .steps((tx) => {
    tx.call("created", calls.Create, { id: tx.input.id });
    return { id: tx.input.id };
  });
const queries = group.queries({ Publish: query });
const ops = group.operations({
  Publish: operation()
    .input(models.Input)
    .output(models.Input)
    .query(queries.Publish),
});
const flow = workflow().inputs(models.Input).outputs(models.Input);
const step = operationStep(ops.Publish).input(0, flow.input(0));
step.compensate(calls.Undo).input(0, step.output(0).at("id"));
flow
  .steps({ publish: step })
  .start("publish")
  .bindOutput(0, step.output(0))
  .onFailure("compensate");
group.workflows({ PublishFlow: flow });
export default dryv.app({ name: "proof" }).groups(group).stores({ main: {} });
