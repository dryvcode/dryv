import { dryv, field, property, schema } from "@dryvcode/author";

const g = dryv.group({ name: "teams" });
const v = g.properties({
  Removed: property.temporal.instant().precision("microsecond"),
});
const Membership = schema({
  deletedAt: field(v.Removed).nullable(),
}).softDelete("deletedAt");
g.schemas({ Membership });
export default dryv.app({ name: "teams" }).groups(g);
