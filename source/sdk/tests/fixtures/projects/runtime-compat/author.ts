import { dryv, field, property, schema } from "@dryvcode/author";

const demo = dryv.group({ name: "demo" });
const values = demo.properties({ Name: property.string() });
demo.schemas({ User: schema({ name: field(values.Name) }) });
export default dryv.app({ name: "runtime-compat" }).groups(demo);
