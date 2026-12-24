import {
  assign,
  dryv,
  field,
  fromInput,
  generatedUuid,
  mutation,
  operation,
  property,
  schema,
  storage,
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
      )
      .onConflict("ignore"),
  );
const remove = operation()
  .role("delete")
  .input({ id: Id })
  .mutation(({ input }) =>
    mutation
      .delete(Item)
      .select(assign(Item.fields.id, fromInput(input.id)))
      .succeedIfMissing(),
  );
domain.operations({ CreateItem: create, RemoveItem: remove });
export default dryv.app({ name: "mutation-parity" }).groups(domain);
