import YAML from "yaml";

/** Preserve compact project argv through both Dryv writes and subsequent Prettier runs. */
export function stringifyUsageDocument(document: YAML.Document): string {
  const commands = document.get("commands", true);
  if (YAML.isSeq(commands)) {
    for (const command of commands.items) {
      if (!YAML.isMap(command)) continue;
      const run = command.get("run", true);
      if (!YAML.isSeq(run)) continue;
      run.flow = true;
      const pair = command.items.find(
        (item) => YAML.isScalar(item.key) && item.key.value === "run",
      );
      if (
        pair &&
        YAML.isScalar(pair.key) &&
        !pair.key.commentBefore?.includes("prettier-ignore")
      ) {
        pair.key.commentBefore = [pair.key.commentBefore, " prettier-ignore"]
          .filter(Boolean)
          .join("\n");
      }
    }
  }
  const actions = document.get("actions", true);
  if (YAML.isMap(actions)) {
    for (const pair of actions.items) {
      const definitions =
        YAML.isScalar(pair.key) &&
        ["files", "final"].includes(String(pair.key.value)) &&
        YAML.isMap(pair.value)
          ? pair.value.items.map((item) => item.value)
          : [pair.value];
      for (const definition of definitions) {
        if (!YAML.isMap(definition)) continue;
        const selected = definition.get("commands", true);
        if (
          YAML.isSeq(selected) &&
          selected.items.every(
            (item) => YAML.isScalar(item) && typeof item.value === "string",
          )
        )
          selected.flow = true;
      }
    }
  }
  return document.toString({ lineWidth: 0, flowCollectionPadding: false });
}
