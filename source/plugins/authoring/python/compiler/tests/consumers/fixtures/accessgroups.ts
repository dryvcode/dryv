import {
  dryv,
  either,
  failure,
  field,
  operation,
  policy,
  property,
  schema,
} from "@dryvcode/author";

const g = dryv.group({ name: "gate" });
const v = g.properties({ Text: property.string(), Flag: property.boolean() });
const models = g.schemas({
  Draft: schema({ title: field(v.Text), code: field(v.Text) }),
});
g.schemas({
  View: schema({
    label: field(v.Text).copiedFrom(models.Draft.field("title")),
  }),
});
const checks = g.operations({
  Check: operation().role("validate").output(v.Flag),
});
const actors = g.policies({
  Admin: policy().custom(),
  Staff: policy().custom(),
});
const rules = g.policies({
  Allowed: policy().decides(checks.Check).includes(actors.Staff),
});
const problems = g.failures({ Invalid: failure("INVALID") });
const send = operation()
  .input({ draft: models.Draft, token: v.Text })
  .sensitiveInput("token")
  .requires(actors.Staff, either(actors.Admin, rules.Allowed))
  .failures(problems.Invalid)
  .failureField(problems.Invalid, "token");
g.operations({ Send: send });
if (send.inputField("draft").at("title").toState().path?.[0] !== "title")
  throw new Error("nested path lost");
export default dryv.app({ name: "gates" }).groups(g);
