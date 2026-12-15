import {
  dryv,
  field,
  operation,
  operationStep,
  port,
  property,
  schema,
  workflow,
  workflowStep,
} from "@dryvcode/author";

const domain = dryv.group({ name: "nestedcompensation" });
const values = domain.properties({ Text: property.string() });
const models = domain.schemas({
  Payload: schema({ text: field(values.Text) }),
});
const operations = domain.operations({
  Echo: operation().input(models.Payload).output(models.Payload),
  Undo: operation().input(models.Payload),
});
const child = workflow()
  .inputs(port("payload", models.Payload))
  .outputs(port("payload", models.Payload));
const call = operationStep(operations.Echo).input(0, child.input(0));
child.steps({ echo: call }).start("echo").bindOutput(0, call.output(0));
const children = domain.workflows({ Child: child });
const parent = workflow()
  .inputs(port("payload", models.Payload))
  .outputs(port("payload", models.Payload));
const nested = workflowStep(children.Child).input(0, parent.input(0));
nested.compensate(operations.Undo).input(0, nested.output(0));
parent.steps({ child: nested }).start("child").bindOutput(0, nested.output(0));
domain.workflows({ Parent: parent });
export default dryv
  .app({ name: "nestedcompensation" })
  .groups(domain)
  .provides(operations.Echo, operations.Undo);
