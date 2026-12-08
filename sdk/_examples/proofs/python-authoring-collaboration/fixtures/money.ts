import { dryv, property } from "@dryvcode/author";
const domain = dryv.group({ name: "money" });
domain.properties({
  Amount: property.number(),
  Price: property.number.money({ currency: "KES", precision: 18, scale: 2 }),
  Cents: property.number.money({ currency: "KES", minorUnits: true }),
  Rating: property.number.rating({ min: 1, max: 10 }),
});
export default dryv.app({ name: "money" }).groups(domain);
