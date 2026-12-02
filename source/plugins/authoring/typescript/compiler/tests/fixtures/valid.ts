import {
  context,
  dryv,
  expression,
  field,
  policy,
  property,
  schema,
} from "@dryvcode/author";

const shared = dryv.group({ name: "shared" });
const values = shared.properties({ Name: property.string() });

const users = dryv.group({ name: "users" });
const expressions = users.expressions({
  CanReadRule: expression.equal(
    context("actor", "name"),
    context("resource", "name"),
  ),
});
const schemas = users.schemas({
  User: schema({ name: field(values.Name) }),
});
const policies = users.policies({
  CanRead: policy()
    .requires({ actor: schemas.User, resource: schemas.User })
    .rule(expressions.CanReadRule),
});
users.policies(policies.CanRead).facets({ http: { root: "/users" } });

export default dryv
  .app({ name: "fixture" })
  .groups(shared, users)
  .policies(policies.CanRead)
  .facets({ http: { root: "/api" } });
