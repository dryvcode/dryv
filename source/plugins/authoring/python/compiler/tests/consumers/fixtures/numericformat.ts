import { dryv, property } from "@dryvcode/author";
const domain = dryv.group({ name: "numericformat" });
domain.properties({
  Score: property.number
    .integer({ format: "score" })
    .range({ min: 0, max: 100 })
    .multipleOf(5),
  Weight: property.number.decimal({
    precision: 12,
    scale: 3,
    format: "weight",
  }),
});
export default dryv.app({ name: "numericformat" }).groups(domain);
