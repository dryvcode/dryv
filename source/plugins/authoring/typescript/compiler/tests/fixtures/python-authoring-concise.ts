import {
  body,
  dryv,
  expression,
  failure,
  field,
  http,
  operation,
  policy,
  property,
  readQuery,
  respond,
  schema,
  storage,
  transactionQuery,
  TransactionReference,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "concise" })
  .facets({ storage: { store: "main" } });
const props = domain.properties({ Text: property.string() });
const users = domain.schemas({
  User: schema({ id: field(props.Text), display_name: field(props.Text) })
    .role("entity")
    .facets({ storage: storage("users").primaryKey("id") }),
});
const models = domain.schemas({
  Task: schema({
    id: field(props.Text),
    reviewer_id: field(props.Text).nullable().relation({
      target: users.User.fields.id,
      cardinality: "many-to-one",
    }),
    user_id: field(props.Text).relation({
      target: users.User.fields.id,
      cardinality: "many-to-one",
    }),
  })
    .role("entity")
    .facets({ storage: storage("tasks").primaryKey("id") }),
  Request: schema({ id: field(props.Text) }),
});
const policies = domain.policies({
  Actor: policy().provides({ user_id: props.Text }),
});
const failures = domain.failures({ Forbidden: failure("forbidden") });
const rules = domain.expressions({
  Allowed: expression.equal(
    expression.context("request", "id"),
    expression.context("actor"),
  ),
});
domain.queries({
  TaskList: readQuery
    .from(models.Task)
    .most(100)
    .select((row) => ({
      id: row.fields.id,
      reviewer: row
        .follow(models.Task.fields.reviewer_id, users.User)
        .select((user) => ({ display_name: user.fields.display_name })),
      user: row
        .follow(models.Task.fields.user_id, users.User)
        .select((user) => ({ display_name: user.fields.display_name })),
    })),
});
const lookup = domain.operations({
  Lookup: operation()
    .input(models.Request)
    .output(models.Request)
    .requires(policies.Actor)
    .effects({ reads: ["main"], transaction: "participant" }),
});
const queries = domain.queries({
  Run: transactionQuery({ store: "main", isolation: "serializable" })
    .input(models.Request)
    .output(models.Request)
    .steps((tx) => {
      tx.require(
        rules.Allowed,
        {
          request: tx.input,
          actor: new TransactionReference<string>({
            kind: "policy",
            policy: policies.Actor.ref(),
            name: "user_id",
          }),
        },
        failures.Forbidden,
      );
      const found = tx.call("found", lookup.Lookup, { id: tx.input.id });
      return { id: found.id };
    }),
});
const run = operation()
  .input(models.Request)
  .output(models.Request)
  .query(queries.Run)
  .requires(policies.Actor)
  .failures(failures.Forbidden);
run.facets({
  http: http("POST", "/tasks")
    .input(run.in, body())
    .output(run.out, respond(200))
    .failure(failures.Forbidden, 403),
});
const runRef = domain.feature("Endpoint").operation("Run", run);
export default dryv
  .app({ name: "concise" })
  .groups(domain)
  .stores({ main: {} })
  .provides(lookup.Lookup, runRef)
  .accessStore("main");
