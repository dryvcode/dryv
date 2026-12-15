import { dryv, operation, property } from "@dryvcode/author";

const group = dryv.group({ name: "catalog" });
const values = group.properties({ Title: property.string() });
const reads = group.operations({
  Personal: operation()
    .role("list")
    .authenticated()
    .output(values.Title)
    .cache({ ttl: 30 }),
  Public: operation()
    .role("list")
    .output(values.Title)
    .cache({ ttl: 10, shared: true }),
});
group.operations({
  Publish: operation()
    .role("create")
    .audit()
    .invalidates(reads.Personal, reads.Public),
});
export default dryv.app({ name: "catalog" }).groups(group);
