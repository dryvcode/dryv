import { dryv, enumMember, property } from "@dryvcode/author";
const group = dryv.group({ name: "enumeration" });
group.properties({
  Status: property
    .enum({
      DRAFT: enumMember("draft", {
        title: "Draft",
        description: "Still being edited",
      }),
      PUBLISHED: enumMember("published", { title: "Published" }),
    })
    .ordered(),
});
export default dryv.app({ name: "enumeration" }).groups(group);
