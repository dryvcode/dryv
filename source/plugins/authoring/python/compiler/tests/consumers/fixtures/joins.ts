import {
  dryv,
  field,
  forkStep,
  joinStep,
  operation,
  operationStep,
  port,
  property,
  schema,
  workflow,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "joins" })
  .facets({ storage: { store: "control" } });
const values = domain.properties({ Text: property.string() });
const models = domain.schemas({
  Message: schema({ text: field(values.Text) }),
});
const operations = domain.operations({
  Echo: operation().input(models.Message).output(models.Message),
  Undo: operation().input(models.Message),
});
const together = workflow()
  .inputs(port("message", models.Message))
  .outputs(port("left", models.Message), port("right", models.Message));
const left = operationStep(operations.Echo).input(0, together.input(0));
const right = operationStep(operations.Echo).input(0, together.input(0));
const both = joinStep("fork", "all")
  .outputs(port("left", models.Message), port("right", models.Message))
  .bindOutput("left", 0, left.output(0))
  .bindOutput("right", 1, right.output(0));
together
  .steps({ fork: forkStep("join"), left, right, join: both })
  .start("fork")
  .transition("fork", "left")
  .transition("fork", "right")
  .transition("left", "join")
  .transition("right", "join")
  .bindOutput(0, both.output(0))
  .bindOutput(1, both.output(1));
const race = workflow()
  .inputs(port("message", models.Message))
  .outputs(port("message", models.Message));
const fast = operationStep(operations.Echo).input(0, race.input(0));
const slow = operationStep(operations.Echo).input(0, race.input(0));
fast.compensate(operations.Undo).input(0, race.input(0));
slow.compensate(operations.Undo).input(0, race.input(0));
const winner = joinStep("fork", "first-success")
  .outputs(port("message", models.Message))
  .bindOutput("fast", 0, fast.output(0))
  .bindOutput("slow", 0, slow.output(0));
race
  .steps({ fork: forkStep("join"), fast, slow, join: winner })
  .start("fork")
  .transition("fork", "fast")
  .transition("fork", "slow")
  .transition("fast", "join")
  .transition("slow", "join")
  .bindOutput(0, winner.output(0))
  .onFailure("park")
  .onCancel("compensate")
  .onRaceLoss("compensate");
const flows = domain.workflows({ Together: together, Race: race });
export default dryv
  .app({ name: "joins" })
  .groups(domain)
  .stores({ control: { execution: { namespace: "joins_execution" } } })
  .provides(operations.Echo, operations.Undo)
  .accessStore("control", { write: true })
  .execution("control", flows.Together, flows.Race);
