#!/usr/bin/env bash
# Renders every PNG and the favicon from branding/svg and branding/social.
# Needs ImageMagick 7 with librsvg. The social card needs JetBrains Mono ExtraBold and
# IBM Plex Sans installed, or a folder holding them: FONT_DIR=/path sdk/branding/build.sh
set -euo pipefail
cd "$(dirname "$0")"

if [ -n "${FONT_DIR:-}" ]; then
  conf=$(mktemp)
  printf '<?xml version="1.0"?><fontconfig><dir>%s</dir><include ignore_missing="yes">/etc/fonts/fonts.conf</include></fontconfig>' "$FONT_DIR" > "$conf"
  export FONTCONFIG_FILE="$conf"
fi

render() { # <svg> <size> <out.png>
  magick -background none -density "$(( $2 * 9 ))" "$1" -resize "$2x$2" -strip "PNG32:$3"
}

# Size rule: below 28 px the ~ drops out and the bar thickens (the small files).
for size in 16 24; do
  render svg/dryv-logo-small.svg "$size" "png/dryv-$size.png"
  render svg/dryv-logo-light-small.svg "$size" "png/dryv-light-$size.png"
done
for size in 32 48 64 128 180 192 256 512 1024; do
  render svg/dryv-logo.svg "$size" "png/dryv-$size.png"
  render svg/dryv-logo-light.svg "$size" "png/dryv-light-$size.png"
done

magick png/dryv-16.png png/dryv-24.png png/dryv-32.png png/dryv-48.png favicon.ico

# Organisation avatar (GitHub, npm, PyPI, Open VSX) and the link-preview card.
render svg/dryv-logo.svg 500 social/dryv-avatar.png
magick -background none -density 96 social/og.svg -strip PNG32:social/dryv-og.png

echo "rendered $(ls png | wc -l) PNGs, favicon.ico, social/dryv-avatar.png and social/dryv-og.png"
