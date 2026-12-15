import { dryv, operation } from "@dryvcode/author";

const orders = dryv.group({ name: "orders" }).timeout(20);
const reports = orders
  .feature("Reports")
  .timeout(10)
  .retry({ maxAttempts: 2, backoff: 1 });
reports.operations({
  Recent: operation().role("list"),
  Search: operation().role("search").timeout(5).retry({ maxAttempts: 1 }),
});
orders.operations({ Browse: operation().role("list") });
const audit = dryv.group({ name: "audit" });
audit.operations({ List: operation().role("list") });
export default dryv
  .app({ name: "timings" })
  .timeout(30)
  .retry({ maxAttempts: 3 })
  .groups(orders, audit);
