"""WT05: Area Shot exact pixel crop (center, edges, odd pixel coordinates at 150% DPI)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t00_trial as wt00  # noqa: E402


def crop_px_expected(ref_img, scale: float, x_pt: float, y_pt: float, w_pt: float, h_pt: float):
    x0 = max(0, min(ref_img.width, round(x_pt * scale)))
    y0 = max(0, min(ref_img.height, round(y_pt * scale)))
    x1 = max(0, min(ref_img.width, round((x_pt + w_pt) * scale)))
    y1 = max(0, min(ref_img.height, round((y_pt + h_pt) * scale)))
    return ref_img.crop((x0, y0, x1, y1))


def main() -> int:
    print("=== WT05: Area Shot exact pixel crop verification ===")
    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Executable not found: {exe}")

    with tempfile.TemporaryDirectory(prefix="pandashot_wt05_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"
        with wc.pattern_window(tmp):
            ref_img, ref_icc, scale = wc.capture_bitblt_reference()
            wc.verify_pattern_markers(ref_img, scale)
            w_pt = ref_img.width / scale
            h_pt = ref_img.height / scale

            regions = [
                ("center", w_pt * 0.25, h_pt * 0.25, 240.0, 180.0),
                ("top_left_edge", 0.0, 0.0, 200.0, 160.0),
                ("bottom_right_edge", w_pt - 200.0, h_pt - 160.0, 200.0, 160.0),
                # Odd pixel coordinates at 150% scaling: 101/1.5 = 67.3333...
                ("odd_pixel", 101.0 / scale, 77.0 / scale, 233.0 / scale, 151.0 / scale),
            ]
            for label, rx, ry, rw, rh in regions:
                out_dir = tmp / label
                st_path = tmp / f"{label}.json"
                rect_str = f"{rx:.6f},{ry:.6f},{rw:.6f},{rh:.6f}"
                subprocess.run(
                    [
                        str(exe),
                        "--shot",
                        "area",
                        "--rect",
                        rect_str,
                        "--out",
                        str(out_dir),
                        "--config-dir",
                        str(cfg),
                        "--status-file",
                        str(st_path),
                    ],
                    check=True,
                    timeout=45,
                )
                st = json.loads(st_path.read_text(encoding="utf-8"))
                if not st.get("ok"):
                    raise RuntimeError(f"Area Shot {label} failed: {st}")
                expected_crop = crop_px_expected(ref_img, scale, rx, ry, rw, rh)
                msg = wt00.compare_exact(Path(st["pdf_path"]), expected_crop, ref_icc, scale)
                print(f"  {label}: PASS ({msg})")

    print("PASS: WT05 Area Shot checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
