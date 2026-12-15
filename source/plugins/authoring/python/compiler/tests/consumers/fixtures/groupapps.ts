import {
  application,
  dryv,
  field,
  operation,
  policy,
  property,
  schema,
  storage,
  surface,
} from "@dryvcode/author";

const experience = dryv
  .group({ name: "experience" })
  .facets({ storage: { store: "main" } });
const data = dryv
  .group({ name: "data" })
  .facets({ storage: { store: "main" } });
const values = data.properties({ Id: property.string.uuid() });
const models = data.schemas({
  Item: schema({ id: field(values.Id) })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("id") }),
});
const operations = data.operations({
  Echo: operation().input(models.Item).output(models.Item),
});
const surfaces = experience.surfaces({ Web: surface.web() });
const api = application()
  .groups(data)
  .provides(operations.Echo)
  .accessStore("main");
const reporting = application()
  .groups(data)
  .consumes(api, operations.Echo)
  .surfaces(surfaces.Web);
const permissions = data.policies({ Permit: policy().custom().role("authorization") });
const gateway = application().groups(data).relays(api, [operations.Echo], {policies: [permissions.Permit]});
experience.applications({ Api: api, Reporting: reporting, Gateway: gateway });
export default dryv
  .app({ name: "groupapps" })
  .groups(experience, data)
  .stores({ main: {} });
