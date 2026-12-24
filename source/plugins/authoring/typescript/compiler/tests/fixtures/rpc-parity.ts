import {
  dryv,
  field,
  operation,
  property,
  rpc,
  schema,
} from "@dryvcode/author";

const group = dryv.group({ name: "files" });
const sync = group.feature("Sync", { scope: "Transport" });
const props = group.properties({ Id: property.string.uuid() });
const models = group.schemas({
  File: schema({ id: field(props.Id) }).role("entity"),
});
group.properties({
  Notice: property.union({
    discriminant: "kind",
    representation: "internal",
    members: { added: models.File, removed: models.File },
  }),
});
sync.operations({
  Push: operation().input({ id: props.Id }).output(models.File).facets({
    rpc: rpc(),
  }),
  Pull: operation()
    .input({ id: props.Id })
    .output(models.File)
    .facets({
      rpc: rpc("files.fetch"),
    }),
});
export default dryv.app({ name: "rpc-parity" }).groups(group);
