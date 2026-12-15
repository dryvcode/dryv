import { dryv, field, property, schema } from "@dryvcode/author";

const group = dryv
  .group({ name: "metadata" })
  .description("A domain")
  .tags("domain")
  .explain("hint", "Domain guidance");
const feature = group
  .feature("Entries")
  .description("An entry feature")
  .tags("feature")
  .explain("hint", "Feature guidance");
const values = feature.properties({
  Text: property
    .string()
    .description("Text value")
    .tags("value")
    .explain("hint", "Value guidance"),
});
feature.schemas({
  Entry: schema({
    title: field(values.Text)
      .description("Title field")
      .tags("field")
      .explain("warning", "Field guidance"),
  })
    .description("An entry")
    .tags("record")
    .explain("hint", "Entry guidance"),
});

export default dryv
  .app({ name: "metadata" })
  .groups(group)
  .description("An application")
  .tags("app")
  .explain("hint", "Application guidance")
  .info({
    title: "Metadata",
    version: "1.2.3",
    description: "Document metadata",
  });
