import {
  dryv,
  field,
  http,
  operation,
  property,
  query,
  readQuery,
  schema,
  storage,
} from "@dryvcode/author";

const reference = dryv.group({ name: "reference" });
const reads = reference.feature("Reads");
const { Code } = reference.properties({ Code: property.string() });
const scheme = reference
  .schema("Scheme", { code: field(Code) })
  .role("entity")
  .facets({ storage: storage("schemes").primaryKey("code") })
  .asRef();
const { ByCode } = reads.queries({
  ByCode: readQuery
    .from(scheme)
    .most(100)
    .params({ prefix: Code })
    .where((row, args) => [row.fields.code.compare("starts-with", args.prefix)])
    .select((row) => ({ code: row.fields.code })),
});
const { SchemeRow } = reads.schemas({ SchemeRow: schema.fromQuery(ByCode) });
SchemeRow.field("code");
const list = reads.operation(
  "ListSchemes",
  operation()
    .input({ prefix: Code })
    .output(SchemeRow, { array: true })
    .query(ByCode, ({ input }) => ({ parameters: { prefix: input.prefix } }))
    .facets(({ input, output }) => ({
      http: http("GET", "/schemes")
        .input(input.prefix, query("prefix"))
        .output(output),
    })),
);
export default dryv
  .app({ name: "reference-api" })
  .groups(reference)
  .provides(list);
