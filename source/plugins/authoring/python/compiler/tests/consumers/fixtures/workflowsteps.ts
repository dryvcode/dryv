import {
  dryv,
  event,
  field,
  operation,
  operationStep,
  port,
  property,
  schema,
  waitFor,
  workflow,
} from "@dryvcode/author";

const g = dryv.group({ name: "publication" });
const values = g.properties({ Digest: property.string() });
const models = g.schemas({ Review: schema({ digest: field(values.Digest) }) });
const ops = g.operations({
  Reserve: operation(),
  Release: operation(),
  Publish: operation().input(models.Review),
});
const events = g.events({
  Approved: event().payload(models.Review).delivery("at-least-once"),
});
const flow = workflow().inputs(port("digest", values.Digest));
const reserve = operationStep(ops.Reserve);
reserve.compensate(ops.Release);
const approval = waitFor(events.Approved, 259200).correlate(
  ["digest"],
  flow.input(0),
);
const publish = operationStep(ops.Publish).input(0, approval.payload());
flow
  .steps({ Reserve: reserve, Approved: approval, Publish: publish })
  .start("Reserve")
  .transition("Reserve", "Approved")
  .transition("Approved", "Publish")
  .onFailure("compensate")
  .onCancel("compensate");
g.workflows({ Publication: flow });
export default dryv
  .app({ name: "publication" })
  .groups(g)
  .provides(ops.Reserve, ops.Release, ops.Publish);
