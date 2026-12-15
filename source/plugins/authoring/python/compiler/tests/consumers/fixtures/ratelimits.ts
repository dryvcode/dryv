import { dryv, field, operation, property, schema } from "@dryvcode/author";

const g = dryv.group({ name: "identity" });
const v = g.properties({ Email: property.string() });
const models = g.schemas({ Draft: schema({ email: field(v.Email) }) });
const signIn = operation().input({ draft: models.Draft });
signIn
  .rateLimit({
    limit: 10,
    window: 900,
    key: signIn.inputField("draft").at("email"),
  })
  .rateLimit({ limit: 100, window: 900, key: { trusted: "client_address" } });
g.operations({ SignIn: signIn });
export default dryv.app({ name: "identity" }).groups(g);
