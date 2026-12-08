import { dryv, field, property, schema, storage } from "@dryvcode/author";

const domain = dryv
  .group({ name: "references" })
  .facets({ storage: { store: "main" } });
const props = domain.properties({ Id: property.string.uuid() });
const targets = domain.schemas({
  Target: schema({ id: field(props.Id), workspace_id: field(props.Id) })
    .role("entity")
    .facets({
      storage: storage("target")
        .primaryKey("id")
        .indexes({ fields: ["id", "workspace_id"], unique: true }),
    }),
});
domain.schemas({
  Source: schema({
    id: field(props.Id),
    workspace_id: field(props.Id),
    target_id: field(props.Id).nullable().relation({
      target: targets.Target.fields.id,
      cardinality: "many-to-one",
    }),
  })
    .role("entity")
    .facets({
      storage: storage("source")
        .primaryKey("id")
        .references("TargetWorkspace", {
          fields: ["target_id", "workspace_id"],
          target: targets.Target,
          targetFields: ["id", "workspace_id"],
        }),
    }),
});
export default dryv
  .app({ name: "references" })
  .groups(domain)
  .stores({ main: {} });
