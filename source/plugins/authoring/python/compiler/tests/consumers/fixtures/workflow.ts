import {
  dryv,
  field,
  operation,
  operationStep,
  port,
  property,
  schema,
  workflow,
} from "@dryvcode/author";

const group = dryv.group({ name: "flow" });
const values = group.properties({ Text: property.string() });
const models = group.schemas({ Message: schema({ text: field(values.Text) }) });
const operations = group.operations({
  Echo: operation().input(models.Message).output(models.Message),
});
const flow = workflow()
  .inputs(port("message", models.Message))
  .outputs(port("message", models.Message));
const echo = operationStep(operations.Echo).input(0, flow.input(0));
flow.steps({ echo }).start("echo").bindOutput(0, echo.output(0));
group.workflows({ EchoFlow: flow });
export default dryv
  .app({ name: "flow" })
  .groups(group)
  .provides(operations.Echo);
