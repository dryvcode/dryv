#!/usr/bin/env bash
# Regenerate the public logo previews and organization avatar with ImageMagick 7 and librsvg.
set -euo pipefail
cd "$(dirname "$0")"

render() {
  magick -background none -density 384 "$1" -resize "$2x$2" -strip "PNG32:$3"
}

render svg/dryv-logo.svg 128 png/dryv-128.png
render svg/dryv-logo-light.svg 128 png/dryv-light-128.png
render svg/dryv-logo.svg 500 social/dryv-avatar.png

echo "Rendered two logo previews and the organization avatar."
