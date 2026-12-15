import { dryv, failure, field, property, schema } from "@dryvcode/author";

const g = dryv.group({ name: "teams" });
const v = g.properties({ Email: property.string() });
const failures = g.failures({ AlreadyInvited: failure("ALREADY_INVITED") });
const Invitation = schema({ email: field(v.Email) }).unique(["email"], {
  failure: failures.AlreadyInvited,
});
g.schemas({ Invitation });
export default dryv.app({ name: "teams" }).groups(g);
