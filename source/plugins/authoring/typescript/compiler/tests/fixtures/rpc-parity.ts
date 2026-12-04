import {
  dryv,
  operation,
  property,
  rpc,
  schema,
  field,
} from "@dryvcode/author";
const group = dryv.group({ name: "files" });
const sync = group.feature("Sync");
const props = group.properties({ Id: property.string.uuid() });
const models = group.schemas({
  File: schema({ id: field(props.Id) }).role("entity"),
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
