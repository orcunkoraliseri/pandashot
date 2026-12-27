#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ICON_DIR="${SCRIPT_DIR}/icons"
mkdir -p "${ICON_DIR}"
TMP_ICONSET="$(mktemp -d)"
trap 'rm -rf "${TMP_ICONSET}"' EXIT
ICONSET_DIR="${TMP_ICONSET}/AppIcon.iconset"
mkdir -p "${ICONSET_DIR}"

uv run --no-project --no-build --with pillow python3 - "${ICON_DIR}" "${ICONSET_DIR}" "${SCRIPT_DIR}/icon-source.png" <<'PY'
"""Generate the panda app icons and system bar template icons."""

from pathlib import Path
import sys

from PIL import Image, ImageDraw

icon_dir = Path(sys.argv[1])
iconset_dir = Path(sys.argv[2])


# The panda logo, rendered from site/icon.svg:
#   rsvg-convert -w 1024 -h 1024 site/icon.svg -o src-tauri/icon-source.png
logo = Image.open(sys.argv[3]).convert("RGBA")


def make_app_icon(size: int) -> Image.Image:
    """The logo with the usual macOS margin (824 of 1024) around it."""
    inner = round(size * 824 / 1024)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    offset = (size - inner) // 2
    img.paste(logo.resize((inner, inner), Image.LANCZOS), (offset, offset))
    return img


def make_tray_icon(busy: bool) -> Image.Image:
    size = 44
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (4, 4, size - 5, size - 5),
        radius=6,
        outline=(0, 0, 0, 255),
        width=4,
    )
    if busy:
        draw.ellipse((14, 14, size - 15, size - 15), fill=(0, 0, 0, 255))
    else:
        draw.rectangle((15, 15, size - 16, size - 16), outline=(0, 0, 0, 255), width=3)
    return img


make_app_icon(32).save(icon_dir / "32x32.png")
make_app_icon(128).save(icon_dir / "128x128.png")
make_tray_icon(busy=False).save(icon_dir / "tray-idle.png")
make_tray_icon(busy=True).save(icon_dir / "tray-busy.png")

for base in (16, 32, 128, 256, 512):
    make_app_icon(base).save(iconset_dir / f"icon_{base}x{base}.png")
    make_app_icon(base * 2).save(iconset_dir / f"icon_{base}x{base}@2x.png")
PY

/usr/bin/iconutil -c icns "${ICONSET_DIR}" -o "${ICON_DIR}/icon.icns"
echo "Generated icons in ${ICON_DIR}"
