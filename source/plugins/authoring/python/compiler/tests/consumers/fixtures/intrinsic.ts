import {
  dryv,
  dynamic,
  field,
  geometry,
  schema,
  unknown,
} from "@dryvcode/author";
const domain = dryv.group({ name: "intrinsic" });
domain.schemas({
  Payload: schema({
    unknown: field(unknown()),
    dynamic: field(dynamic()).optional(),
    position: field(
      geometry({
        shape: "point",
        srid: 4326,
        dimensions: "xyz",
        geography: true,
      }),
    ),
  }),
});
export default dryv.app({ name: "intrinsic" }).groups(domain);
