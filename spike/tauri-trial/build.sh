#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ICON_DIR="${SCRIPT_DIR}/src-tauri/icons"

if [[ ! -f "${ICON_DIR}/icon.icns" || ! -f "${ICON_DIR}/32x32.png" || ! -f "${ICON_DIR}/128x128.png" ]]; then
  mkdir -p "${ICON_DIR}"
  TMP_ICONSET="$(mktemp -d)"
  trap 'rm -rf "${TMP_ICONSET}"' EXIT
  ICONSET_DIR="${TMP_ICONSET}/AppIcon.iconset"
  mkdir -p "${ICONSET_DIR}"

  uv run --no-project --no-build --with pillow python3 - "${ICON_DIR}" "${ICONSET_DIR}" <<'PY'
import sys
from pathlib import Path
from PIL import Image, ImageDraw

icon_dir = Path(sys.argv[1])
iconset_dir = Path(sys.argv[2])

def make_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (28, 88, 168, 255))
    draw = ImageDraw.Draw(img)
    pad = max(2, size // 8)
    draw.rectangle((pad, pad, size - pad - 1, size - pad - 1), outline=(255, 255, 255, 255), width=max(1, size // 16))
    return img

make_icon(32).save(icon_dir / "32x32.png")
make_icon(128).save(icon_dir / "128x128.png")

for base in (16, 32, 128, 256, 512):
    make_icon(base).save(iconset_dir / f"icon_{base}x{base}.png")
    make_icon(base * 2).save(iconset_dir / f"icon_{base}x{base}@2x.png")
PY

  /usr/bin/iconutil -c icns "${ICONSET_DIR}" -o "${ICON_DIR}/icon.icns"
fi

cd "${SCRIPT_DIR}"
if [[ ! -d node_modules ]]; then
  npm install
fi

MACOSX_DEPLOYMENT_TARGET=13.0 npx tauri build --target universal-apple-darwin --bundles app
