import {
  dryv,
  field,
  operation,
  property,
  schema,
  storage,
  mutation,
  assign,
  fromInput,
  generatedUuid,
} from "@dryvcode/author";
const domain = dryv.group({ name: "domain" });
const { Id, Name } = domain.properties({
  Id: property.string.uuid(),
  Name: property.string(),
});
const { Item } = domain.schemas({
  Item: schema({ id: field(Id).system(), name: field(Name) })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("id") }),
});
const create = operation()
  .role("create")
  .input({ name: Name })
  .mutation(({ input }) =>
    mutation
      .create(Item)
      .set(
        assign(Item.fields.id, generatedUuid()),
        assign(Item.fields.name, fromInput(input.name)),
      ),
  );
domain.operations({ CreateItem: create });
export default dryv.app({ name: "mutation-parity" }).groups(domain);
