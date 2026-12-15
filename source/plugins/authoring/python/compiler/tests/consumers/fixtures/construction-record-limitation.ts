import {
  dryv,
  field,
  operation,
  property,
  schema,
  transactionQuery,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "construction" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Text: property.string(),
  Count: property.number.integer(),
  Flag: property.boolean(),
});
const compound = domain.properties({
  Pair: property.tuple(values.Text, values.Count),
  Scores: property.record(values.Text, values.Count),
  State: property.enum({ OPEN: "open", CLOSED: "closed" }),
  Profile: property.composite({
    city: field(values.Text),
    active: field(values.Flag),
  }),
});
const models = domain.schemas({
  Request: schema({ label: field(values.Text) }),
  Result: schema({
    note: field(values.Text).nullable(),
    profile: field(compound.Profile),
    tags: field(values.Text).array({ min: 1, max: 3 }),
    pair: field(compound.Pair),
    scores: field(compound.Scores),
    state: field(compound.State),
  }),
});
const operations = domain.operations({
  Echo: operation()
    .input(models.Result)
    .output(models.Result)
    .effects({ reads: ["main"], transaction: "participant" }),
});
domain.queries({
  Build: transactionQuery({ store: "main" })
    .input(models.Request)
    .output(models.Result)
    .steps((tx) =>
      tx.call("echo", operations.Echo, {
        note: null,
        profile: { city: tx.input.label, active: true },
        tags: ["authored", "typed"],
        pair: ["first", 1],
        scores: { first: 1 },
        state: "open",
      }),
    ),
});
export default dryv
  .app({ name: "construction" })
  .groups(domain)
  .stores({ main: {} })
  .provides(operations.Echo)
  .accessStore("main");
