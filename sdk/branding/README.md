# Dryv brand

A rounded dark tile. Inside it sits a short orange bar and, below it, a cream tapered pot with softly rounded corners. A `~` is cut into the pot.

<p>
  <img src="png/dryv-128.png" width="96" alt="dryv logo">
  <img src="png/dryv-light-128.png" width="96" alt="dryv logo, light">
  <img src="png/dryv-32.png" width="32" alt="dryv logo at 32 px">
  <img src="png/dryv-16.png" width="16" alt="dryv logo at 16 px, small version">
</p>

## Files

| File                                                        | Use                                                                                   |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| `svg/dryv-logo.svg`                                         | Primary logo: dark tile, with `~`                                                     |
| `svg/dryv-logo-small.svg`                                   | Dark, below 28 px: no `~`, thicker bar                                                |
| `svg/dryv-logo-light.svg`                                   | Light tile, with `~`                                                                  |
| `svg/dryv-logo-light-small.svg`                             | Light, below 28 px                                                                    |
| `svg/dryv-glyph.svg`                                        | One colour (`currentColor`), no tile: editor activity bars and other monochrome slots |
| `png/dryv-{16…1024}.png`, `png/dryv-light-{16…1024}.png`    | Rendered sizes; 16 and 24 use the small version                                       |
| `favicon.ico`                                               | 16, 24, 32 and 48 px                                                                  |
| `social/dryv-avatar.png`                                    | 500 × 500 organisation avatar (GitHub, npm, PyPI, Open VSX)                           |
| `social/dryv-og.png`                                        | 1200 × 630 link preview (from `social/og.svg`)                                        |
| `svg/dryv-file-icon.svg`                                    | Editor file icon for Dryv files (32-unit grid, shown at 16 px)                        |
| `svg/dryv-folder-icon.svg`, `svg/dryv-folder-open-icon.svg` | Editor folder icons for `dryv` and `.dryv`                                            |
| `badge/built-with-dryv.svg`                                 | README badge, 14 px mark, no `~`                                                      |

Regenerate the PNGs after changing an SVG with `sdk/branding/build.sh`. It needs ImageMagick with librsvg, plus the two brand fonts for the social card (IBM Plex Sans and JetBrains Mono, SIL OFL 1.1, not included). The name and logo are trademarks; see [TRADEMARKS.md](TRADEMARKS.md).

## File and folder icons

These are icon-theme style: flat shapes on a transparent background, with no tile and no `~`. Dryv files get the bar-and-pot shape in copper (`#E8B07E` bar, `#B8743F` pot). Dryv folders are brown (`#A8693A`, open `#86522C`) with a cream mark (`#F6E1CB`) as an emblem.

The VS Code extension ships them as the **Dryv** file icon theme (_Preferences → File Icon Theme → Dryv_). It marks `dryv/`, `.dryv/`, `dryv.yaml`, `dryv.lock`, `dryv.pack.yaml`, `dryv.author.yaml`, `dryv.server.yaml`, `*.dryv.ts` and `*.author.py`. Other files and folders get matching grey icons.

## Badge

[![built with dryv](badge/built-with-dryv.svg)](https://dryvcode.com)

```markdown
[![built with dryv](https://dryvcode.com/badge/built-with-dryv.svg)](https://dryvcode.com)
```

## Geometry (viewBox 0 0 64 64)

- **Tile:** `rect 64×64, rx 16`.
- **Artwork group:** `translate(32 32) scale(1.15) translate(-32 -34)`. The artwork is 15% larger than the original and centred in the tile.
- **Bar:** `x 19, y 16, 26×6, rx 3`. Below 28 px: `x 18, y 14.75, 28×8.5, rx 4.25`.
- **Pot:** `M19 29H45L40 50H24Z`, filled and stroked in the pot colour with a 4-unit round-joined stroke. The stroke is what rounds the corners.
- **Tilde:** `M24 38C26.5 32.5 29.5 32.5 32 37C34.5 41.5 37.5 41.5 40 36`, moved down 2.5, stroke 3.4, round caps.

## Colours

| Token       | Hex       | Role                                 |
| ----------- | --------- | ------------------------------------ |
| Espresso    | `#1B120E` | Dark tile; text on light             |
| Copper      | `#D18A52` | Bar; accents on dark                 |
| Cream       | `#F7F1E7` | Pot on dark; light tile              |
| Copper deep | `#A8622F` | Links and focus on light backgrounds |
| Sand        | `#F2ECE3` | Page background (light)              |
| Roast       | `#110B08` | Page background (dark)               |
| Muted       | `#6A5A4D` | Secondary text (light)               |
| Line        | `#E0D5C7` | Borders (light)                      |

The light variant swaps tile and pot: a cream tile with an espresso pot. The bar stays copper.

## Type

- **Wordmark:** `dryv`, lowercase, JetBrains Mono ExtraBold (800), letter-spacing about −0.03em. It sits to the right of the icon (horizontal) or below it (stacked).
- **Text:** IBM Plex Sans. **Code and labels:** JetBrains Mono.

## Rules

- 28 px and larger: the full logo with the `~`. Below 28 px (favicons, tabs, sidebars, badges): the small files.
- The `~` always uses the tile colour. It's a cut-out, never a colour of its own.
- Don't remove the pot's rounded corners, shorten the pot, or use the `~` version below 28 px.
