# Dryvcode brand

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

The logo uses an espresso tile (`#1B120E`), copper bar (`#D18A52`) and cream pot (`#F7F1E7`). Its light variant reverses the tile and pot colors. The small variants omit the wave and thicken the bar for legibility.

## Editor icons

The plain file and folder icons identify general Dryv entries. Author entries use a centered gold pencil and packs use a centered gold parcel. Both badges use `#FFE581` on transparent artwork sized for a 16 px Explorer icon.

| Entry  | File                                 | Closed folder                          | Open folder                                 |
| ------ | ------------------------------------ | -------------------------------------- | ------------------------------------------- |
| Author | [SVG](svg/dryv-file-author-icon.svg) | [SVG](svg/dryv-folder-author-icon.svg) | [SVG](svg/dryv-folder-author-open-icon.svg) |
| Pack   | [SVG](svg/dryv-file-pack-icon.svg)   | [SVG](svg/dryv-folder-pack-icon.svg)   | [SVG](svg/dryv-folder-pack-open-icon.svg)   |

## Regeneration

```sh
bash assets/branding/build.sh
```

Run from the repository root with ImageMagick 7 and librsvg installed. This generates only the two 128 px previews and the avatar; it needs no fonts.

Website favicons, application icon sizes, and the social card source and exports belong to the separately distributed Platform repository at `assets/branding/`. Its build script refreshes the assets served by the public website and web app. Shared SVG designs remain here; Platform maintains explicit copies of the source logos it needs, without a runtime dependency on this checkout.

Keep new exports limited to documented consumers. Generate website-specific sizes in Platform rather than adding every possible raster size here. Shared file and folder icon originals remain public; extension theme configuration and packaging belong to Platform.

## Usage

Use the logos without stretching or changing their colors. Keep dark and light variants legible against their backgrounds. File and folder icons use transparent backgrounds and copper/brown tones; the monochrome glyph inherits its surrounding text color.

The names and artwork are trademarks. See [TRADEMARKS.md](../../docs/contributing/branding.md) for usage guidance.
