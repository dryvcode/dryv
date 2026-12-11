import {
  body,
  dryv,
  field,
  http,
  operation,
  property,
  respond,
  schema,
  storage,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "hardening" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({ Text: property.string() });
const base = domain.schemas({
  Base: schema({ id: field(values.Text) })
    .abstract()
    .facets({ storage: storage().primaryKey("id") }),
});
const models = domain.schemas({
  Concrete: schema({ title: field(values.Text) })
    .extends(base.Base)
    .role("entity")
    .facets({ storage: storage("concrete").store("main") }),
  Payload: schema({ value: field(values.Text) }),
});
const operations = domain.operations({
  Neither: operation(),
  InputOnly: operation().input(models.Payload),
  OutputOnly: operation().output(models.Payload),
  DefaultEffects: operation().effects({ writes: ["main"] }),
});
const echo = operation()
  .input(models.Payload)
  .output(models.Payload)
  .effects({ reads: ["main"], writes: ["main"], transaction: "participant" });
echo.facets({
  http: http("POST", "/echo")
    .input(echo.in, body())
    .output(echo.out, respond(201)),
});
const echoRef = domain.feature("Endpoint").operation("Echo", echo);
export default dryv
  .app({ name: "hardening" })
  .groups(domain)
  .stores({ main: {} })
  .provides(
    echoRef,
    operations.Neither,
    operations.InputOnly,
    operations.OutputOnly,
    operations.DefaultEffects,
  )
  .accessStore("main", { write: true });
