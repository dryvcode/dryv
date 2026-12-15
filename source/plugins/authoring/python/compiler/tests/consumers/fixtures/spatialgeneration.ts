import {
  dryv,
  expression,
  field,
  geometry,
  property,
  schema,
  storage,
} from "@dryvcode/author";
const domain = dryv
  .group({ name: "spatialgeneration" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Id: property.string.uuid(),
  Area: property.number.double(),
});
const bases = domain.schemas({
  Boundary: schema({
    id: field(values.Id),
    outline: field(geometry({ shape: "polygon", srid: 4326 })),
    maybe_outline: field(geometry({ shape: "polygon", srid: 4326 })).nullable(),
  }).abstract(),
});
const rules = domain.expressions({
  Area: expression.spatial.area("outline"),
  Center: expression.spatial.centroid("outline"),
  Envelope: expression.spatial.envelope("outline"),
  MaybeArea: expression.spatial.area("maybe_outline"),
});
domain.schemas({
  Place: schema({
    area: field(values.Area).system().generated(rules.Area),
    maybe_area: field(values.Area)
      .system()
      .nullable()
      .generated(rules.MaybeArea),
    center: field(geometry({ shape: "point", srid: 4326 })).generated(
      rules.Center,
    ),
    envelope: field(geometry({ shape: "any", srid: 4326 })).generated(
      rules.Envelope,
    ),
  })
    .extends(bases.Boundary)
    .role("entity")
    .facets({ storage: storage("places").primaryKey("id") }),
});
export default dryv
  .app({ name: "spatialgeneration" })
  .groups(domain)
  .stores({ main: {} });
