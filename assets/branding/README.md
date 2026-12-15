# dryv branding

Shared artwork for the public Dryvcode project: canonical SVG logos, file and folder icons, the built-with badge, two PNG previews, and the organization avatar.

<p>
  <img src="png/dryv-128.png" width="96" alt="Dryvcode logo">
  <img src="png/dryv-light-128.png" width="96" alt="Dryvcode light logo">
</p>

| Files                                                                                 | Purpose                                           |
| ------------------------------------------------------------------------------------- | ------------------------------------------------- |
| `svg/dryv-logo.svg`, `svg/dryv-logo-light.svg`                                        | Main dark and light logos                         |
| `svg/dryv-logo-small.svg`, `svg/dryv-logo-light-small.svg`                            | Simplified logos for display below 28 px          |
| `svg/dryv-glyph.svg`                                                                  | Monochrome mark using `currentColor`              |
| `svg/dryv-file-icon.svg`, `svg/dryv-folder-icon.svg`, `svg/dryv-folder-open-icon.svg` | Shared Dryv file and folder artwork               |
| `badge/built-with-dryv.svg`                                                           | Badge for projects built with Dryv                |
| `png/dryv-128.png`, `png/dryv-light-128.png`                                          | Ready-to-use documentation previews               |
| `social/dryv-avatar.png`                                                              | 500 × 500 organization and package-profile avatar |

Write the wordmark as **dryv**. The standard logo uses an espresso tile (`#1B120E`), copper bar (`#D18A52`) and cream cup (`#F7F1E7`) with a tilde. Its light variant reverses the tile and cup colors. Use the standard mark for favicons at every size. The compact mark omits the tilde for tiny inline and editor icons.

## Editor icons

Use a solid gold pencil for author entries and a smaller parcel for packs. Keep the cup fully visible. The symbols have fine interior seams and no outer strokes.

| Entry   | File                                          | Closed folder                                     | Open folder                                                 |
| ------- | --------------------------------------------- | ------------------------------------------------- | ----------------------------------------------------------- |
| General | ![dryv file](svg/dryv-file-icon.svg)          | ![dryv folder](svg/dryv-folder-icon.svg)          | ![Open dryv folder](svg/dryv-folder-open-icon.svg)          |
| Author  | ![Author file](svg/dryv-file-author-icon.svg) | ![Author folder](svg/dryv-folder-author-icon.svg) | ![Open author folder](svg/dryv-folder-author-open-icon.svg) |
| Pack    | ![Pack file](svg/dryv-file-pack-icon.svg)     | ![Pack folder](svg/dryv-folder-pack-icon.svg)     | ![Open pack folder](svg/dryv-folder-pack-open-icon.svg)     |

- Files keep the symbol close to the lower right of the copper cup. The gold is `#E29C32` on light surfaces and `#FFD078` on dark surfaces.
- Folders keep the cream cup centered on the front panel in both states. A smaller gold symbol (`#FFD16C`) extends slightly past the lower-right corner, inside the transparent canvas.
- Check the set at 16 px in light and dark themes. General entries such as `dryv.yaml` have no symbol. Use the author artwork for `author.py` and `author.ts`, and the pack artwork for `dryv.pack.yaml`.

## Regeneration

```sh
bash assets/branding/build.sh
```

Run from the repository root with ImageMagick 7 and librsvg installed. This generates only the two 128 px previews and the avatar; it needs no fonts.

The dryv Code platform maintains website favicons and application exports separately. The editor SVGs here are the originals. The platform keeps matching copies in its own editor artwork directory with the final `-icon` removed from each filename.

Keep new exports limited to documented consumers. Generate website-specific sizes in Platform rather than adding every possible raster size here. Shared file and folder icon originals remain public; extension theme configuration and packaging belong to Platform.

## Usage

Use the logos without stretching or changing their colors. Keep dark and light variants legible against their backgrounds. File and folder icons use transparent backgrounds and copper/brown tones; the monochrome glyph inherits its surrounding text color.

The names and artwork are trademarks. See [branding and trademarks](../../docs/contributing/branding.md) for usage guidance.
