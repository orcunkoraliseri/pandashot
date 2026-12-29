"""Generate high-contrast Windows tray icons visible on both light and dark taskbars."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ICONS_DIR = Path(__file__).resolve().parent.parent / "src-tauri" / "icons"


def make_win_tray_icon(busy: bool) -> Image.Image:
    """Create a 64x64 RGBA tray icon with strong contrast against both #000000 and #FFFFFF."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer bright white halo/rim (visible on dark taskbars) around a deep charcoal rounded tile
    # (visible on light taskbars).
    draw.rounded_rectangle(
        (3, 3, size - 4, size - 4),
        radius=12,
        fill=(26, 32, 42, 255),
        outline=(248, 250, 252, 255),
        width=4,
    )

    if busy:
        # Bright amber active indicator dot with crisp white ring inside the dark tile.
        draw.ellipse(
            (17, 17, size - 18, size - 18),
            fill=(245, 166, 35, 255),
            outline=(248, 250, 252, 255),
            width=4,
        )
    else:
        # Crisp white inner viewfinder square matching the macOS icon silhouette.
        draw.rounded_rectangle(
            (18, 18, size - 19, size - 19),
            radius=4,
            outline=(248, 250, 252, 255),
            width=5,
        )

    return img


def main() -> None:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    make_win_tray_icon(busy=False).save(ICONS_DIR / "tray-win-idle.png", format="PNG")
    make_win_tray_icon(busy=True).save(ICONS_DIR / "tray-win-busy.png", format="PNG")
    print(f"Generated Windows tray icons in {ICONS_DIR}")


if __name__ == "__main__":
    main()
