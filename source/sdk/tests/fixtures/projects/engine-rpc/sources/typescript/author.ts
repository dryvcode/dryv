import { dryv, field, property, schema } from "@dryvcode/author";

const users = dryv.group({ name: "users" });
const values = users.properties({ Name: property.string() });
users.schemas({ User: schema({ name: field(values.Name) }) });

export default dryv.app({ name: "authored" }).groups(users);
