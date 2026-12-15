import {
  dryv,
  field,
  operation,
  policy,
  property,
  schema,
  storage,
} from "@dryvcode/author";

const orders = dryv.group({ name: "orders" });
const values = orders.properties({
  Id: property.string.uuid(),
  TenantId: property.string.uuid(),
});
const models = orders.schemas({
  Order: schema({
    id: field(values.Id),
    tenantId: field(values.TenantId),
  }).facets({ storage: storage("orders") }),
});
const policies = orders.policies({
  CurrentScope: policy()
    .custom()
    .provides({ id: values.Id, tenantId: values.TenantId }),
});
const listOrders = operation()
  .role("list")
  .input({ order: models.Order })
  .output(models.Order)
  .requires(policies.CurrentScope)
  .scope(
    {
      target: models.Order.field("tenantId"),
      source: { policy: policies.CurrentScope, name: "tenantId" },
    },
    {
      target: models.Order.field("id"),
      source: { policy: policies.CurrentScope, name: "id" },
    },
  );
orders.operations({ ListOrders: listOrders, Refresh: operation() });

export default dryv.app({ name: "operation-scope-parity" }).groups(orders);
