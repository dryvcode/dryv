import {
  dryv,
  field,
  http,
  operation,
  property,
  respond,
  schema,
} from "@dryvcode/author";
const group = dryv.group({ name: "arrayoutputs" });
const values = group.properties({ Text: property.string() });
const models = group.schemas({ Item: schema({ name: field(values.Text) }) });
const listed = operation().output(models.Item, { array: true });
const codes = operation().output(values.Text, { array: true });
listed.facets(({ output }) => ({
  http: http("GET", "/items").output(output, respond(200)),
}));
codes.facets(({ output }) => ({
  http: http("GET", "/codes").output(output, respond(200)),
}));
const operations = group
  .feature("Endpoints")
  .operations({ List: listed, Codes: codes });
export default dryv
  .app({ name: "arrayoutputs" })
  .groups(group)
  .provides(operations.List, operations.Codes);
