import { dryv, theme, themeMode, token } from "@dryvcode/author";

const group = dryv.group({ name: "theme" });
group.themes({
  Brand: theme(
    {
      white: token.color("#ffffff"),
      black: token.color("#000000"),
      background: token.alias("color", "white"),
      spacing: token.dimension(8),
    },
    { "surface.background": "background" },
    {
      dark: themeMode(
        { "surface.background": "black" },
        { color_scheme: "dark" },
      ),
    },
  ),
});
export default dryv.app({ name: "theme" }).groups(group);
