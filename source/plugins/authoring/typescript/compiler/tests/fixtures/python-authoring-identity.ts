import { dryv, field, property, schema, storage } from "@dryvcode/author";

const domain = dryv
  .group({ name: "identityparity" })
  .facets({ storage: { store: "main" } });
const props = domain.properties({ Id: property.string.uuid() });
const base = domain.schemas({
  Base: schema({ id: field(props.Id) })
    .abstract()
    .facets({ storage: storage().primaryKey("id") }),
});
const middle = domain.schemas({
  Middle: schema({ workspace_id: field(props.Id) })
    .abstract()
    .extends(base.Base)
    .facets({
      storage: storage().indexes({
        fields: ["id", "workspace_id"],
        unique: true,
      }),
    }),
});
domain.schemas({
  Leaf: schema({ label: field(props.Id) })
    .extends(middle.Middle)
    .role("entity")
    .facets({ storage: storage("leaves") }),
  Automatic: schema({ _id: field(props.Id) })
    .role("entity")
    .facets({ storage: storage("automatic").primaryKey("_id") }),
});
export default dryv
  .app({ name: "identityparity" })
  .groups(domain)
  .stores({ main: {} });
