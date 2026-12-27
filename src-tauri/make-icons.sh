#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ICON_DIR="${SCRIPT_DIR}/icons"
mkdir -p "${ICON_DIR}"
TMP_ICONSET="$(mktemp -d)"
trap 'rm -rf "${TMP_ICONSET}"' EXIT
ICONSET_DIR="${TMP_ICONSET}/AppIcon.iconset"
mkdir -p "${ICONSET_DIR}"

uv run --no-project --no-build --with pillow python3 - "${ICON_DIR}" "${ICONSET_DIR}" <<'PY'
"""Generate minimal original app icons and system bar template icons."""

from pathlib import Path
import sys

from PIL import Image, ImageDraw

icon_dir = Path(sys.argv[1])
iconset_dir = Path(sys.argv[2])


def make_app_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (24, 78, 152, 255))
    draw = ImageDraw.Draw(img)
    pad = max(2, size // 7)
    stroke = max(1, size // 16)
    draw.rounded_rectangle(
        (pad, pad, size - pad - 1, size - pad - 1),
        radius=max(2, size // 8),
        outline=(255, 255, 255, 255),
        width=stroke,
    )
    inner = max(4, size // 3)
    draw.rectangle(
        (inner, inner, size - inner - 1, size - inner - 1),
        fill=(255, 255, 255, 255),
    )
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
