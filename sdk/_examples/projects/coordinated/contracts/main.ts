import { dryv, field, operation, policy, projection, property, schema, storage, value } from "@dryvcode/author";

const database = dryv.app({ name: "database" });
const api = dryv.app({ name: "api" });
const web = dryv.app({ name: "web" });
const domain = dryv.group({ name: "domain" }).facets({ storage: { namespace: "domain", store: "main" } });
const operational = dryv.group({ name: "operational" }).facets({ storage: { namespace: "operational", store: "operations" } });
const values = domain.properties({ Id: property.string.uuid(), Name: property.string() });
const customers = domain.schemas({
  Customer: schema({ id: field(values.Id).system(), name: field(values.Name) })
    .role("entity").facets({ storage: storage("customers").primaryKey("id") }),
});
const orders = domain.schemas({
  Order: schema({
    id: field(values.Id).system(),
    customerId: field(values.Id).relation({ target: () => customers.Customer.field("id"), cardinality: "many-to-one" }),
  }).role("entity").facets({ storage: storage("orders").primaryKey("id") }),
});
const requests = domain.schemas({ CustomerRequest: schema({}).projection(projection(customers.Customer).purpose("create").pick("name")) });
const expressions = domain.expressions({ Allowed: value(true) });
const policies = domain.policies({ Authorized: policy().rule(expressions.Allowed) });
const ops = domain.operations({
  CreateOrder: operation().input(requests.CustomerRequest).output(orders.Order).requires(policies.Authorized),
  ResolveCustomer: operation().input({ id: values.Id }).output(customers.Customer),
});
operational.schemas({
  Publication: schema({
    id: field(values.Id).system(),
    customerId: field(values.Id).relation({ target: () => customers.Customer.field("id"), cardinality: "many-to-one", enforcement: "reference", resolver: { application: database, operation: ops.ResolveCustomer } }),
  }).role("entity").facets({ storage: storage("publications").primaryKey("id") }),
});
database.groups(domain, operational).provides(ops.CreateOrder, ops.ResolveCustomer).accessStore("main", { write: true }).accessStore("operations", { write: true });
api.groups(domain).provides(ops.CreateOrder).consumes(database, ops.CreateOrder);
api.group({ name: "api.interfaces" });
web.groups(domain).consumes(api, ops.CreateOrder);
export default dryv.project({ name: "coordinated" }).stores({ main: {}, operations: {} }).apps(database, api, web);
