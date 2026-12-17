import {
  dryv,
  expression,
  field,
  projection,
  property,
  readQuery,
  schema,
  storage,
  transactionQuery,
} from "@dryvcode/author";

const domain = dryv
  .group({ name: "objectcomputation" })
  .facets({ storage: { store: "main" } });
const values = domain.properties({
  Id: property.string.uuid(),
  Title: property.string(),
});
const nested = domain.schemas({
  Details: schema({ title: field(values.Title) }),
});
const models = domain.schemas({
  Item: schema({
    id: field(values.Id),
    title: field(values.Title),
    details: field(nested.Details),
  })
    .role("entity")
    .facets({ storage: storage("items").primaryKey("id") }),
});
const projections = domain.schemas({
  Card: schema({}).projection(
    projection(models.Item).purpose("custom").pick("title"),
  ),
  Selected: schema({}).projection(
    projection(models.Item).purpose("custom").pick("id", "title"),
  ),
});
const rules = domain.expressions({
  ItemOf: expression.context("record"),
  DetailsOf: expression.context("record", "details"),
  CardOf: expression.context("card"),
  SelectedOf: expression.context("selected"),
});
domain.queries({
  Items: readQuery
    .from(models.Item)
  .most(100)
    .select((row) => ({
      id: row.fields.id,
      details: row.compute(rules.DetailsOf, nested.Details),
    })),
  CopyItem: transactionQuery({ store: "main", readOnly: true })
    .input(models.Item)
    .output(models.Item)
    .steps((tx) =>
      tx.evaluate("item", rules.ItemOf, { record: tx.input }, models.Item),
    ),
  CopyCard: transactionQuery({ store: "main", readOnly: true })
    .input(projections.Card)
    .output(projections.Card)
    .steps((tx) => {
      const card = tx.evaluate(
        "card",
        rules.CardOf,
        { card: tx.input },
        projections.Card,
      );
      return { title: card.title };
    }),
  CopySelected: transactionQuery({ store: "main", readOnly: true })
    .input(projections.Selected)
    .output(projections.Selected)
    .steps((tx) =>
      tx.evaluate(
        "selected",
        rules.SelectedOf,
        { selected: tx.input },
        projections.Selected,
      ),
    ),
});
export default dryv
  .app({ name: "objectcomputation" })
  .groups(domain)
  .stores({ main: {} })
  .accessStore("main");
