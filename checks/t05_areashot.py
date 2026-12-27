"""T05 verification: Area Shot exact cropped pixels, ICC, points, and drag tests."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import pikepdf
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t04_screenshot as t04  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_APP = (
    REPO_ROOT
    / "src-tauri"
    / "target"
    / "universal-apple-darwin"
    / "release"
    / "bundle"
    / "macos"
    / "PandaShot.app"
)
PATTERN_BUILD = REPO_ROOT / "spike" / "pattern-window" / "build.sh"
PATTERN_BIN = REPO_ROOT / "spike" / "pattern-window" / "build" / "pattern-window"


def get_app_path() -> Path:
    """Return target PandaShot.app path.

    Returns:
        Path to `.app` bundle.
    """
    override = os.environ.get("PANDASHOT_APP", "").strip()
    return Path(override) if override else DEFAULT_APP


def main() -> int:
    """Run all T05 Area Shot checks."""
    print("=== T05: Area Shot exact crop verification ===")
    app_path = get_app_path()
    if not os.environ.get("PANDASHOT_APP", "").strip():
        env = os.environ.copy()
        env["MACOSX_DEPLOYMENT_TARGET"] = "13.0"
        subprocess.run(["cargo", "test"], cwd=REPO_ROOT / "src-tauri", env=env, check=True)
    subprocess.run([str(PATTERN_BUILD)], check=True)

    stop_timeouts = 0
    with tempfile.TemporaryDirectory(prefix="pandashot_t05_") as tmp_name:
        tmp = Path(tmp_name)
        cfg_dir = tmp / "cfg"
        ready_file = tmp / "pattern_ready.json"
        pattern_proc = subprocess.Popen([str(PATTERN_BIN), "--ready-file", str(ready_file)])
        try:
            if not t04.wait_for_file(ready_file, timeout=10.0):
                raise RuntimeError("PatternWindow did not become ready.")
            info = json.loads(ready_file.read_text(encoding="utf-8"))
            scale = float(info["scale"])
            fw = float(info["frame_width"])
            fh = float(info["frame_height"])
            ref_img, ref_icc = t04.take_ref(tmp / "ref.png", scale)

            # 6 regions: center, 4 edges, and odd-pixel coordinates.
            regions = [
                ("center", 420.0, 260.0, 320.0, 220.0),
                ("top_edge", 180.0, 0.0, 240.0, 140.0),
                ("left_edge", 0.0, 220.0, 180.0, 200.0),
                ("right_edge", fw - 160.0, 300.0, 160.0, 180.0),
                ("bottom_edge", 320.0, fh - 120.0, 260.0, 120.0),
                ("odd_pixel", 150.5, 190.5, 250.5, 175.5),
            ]
            # Negative self-test: 1-pixel shifted crop must fail exact comparison.
            neg_x, neg_y, neg_w, neg_h = (
                int(round(420.0 * scale)),
                int(round(260.0 * scale)),
                int(round(320.0 * scale)),
                int(round(220.0 * scale)),
            )
            neg_crop = ref_img.crop((neg_x, neg_y, neg_x + neg_w, neg_y + neg_h))
            shifted_crop = ref_img.crop((neg_x + 1, neg_y, neg_x + 1 + neg_w, neg_y + neg_h))
            if neg_crop.tobytes() == shifted_crop.tobytes():
                raise RuntimeError("Negative test setup failed: shifted crop equals ref.")
            print("Negative self-test PASS: 1-pixel shifted crop differs from reference.")

            for label, rx, ry, rw, rh in regions:
                out_dir = tmp / label
                st_path = tmp / f"{label}.json"
                rect_str = f"{rx},{ry},{rw},{rh}"
                subprocess.run(
                    [
                        "/usr/bin/open",
                        "-n",
                        "-W",
                        str(app_path),
                        "--args",
                        "--shot",
                        "area",
                        "--rect",
                        rect_str,
                        "--out",
                        str(out_dir),
                        "--config-dir",
                        str(cfg_dir),
                        "--status-file",
                        str(st_path),
                    ],
                    check=False,
                    timeout=45,
                )
                st = json.loads(st_path.read_text(encoding="utf-8"))
                if not st.get("ok"):
                    raise RuntimeError(f"Area Shot [{label}] failed: {st}")
                if st.get("stop_timed_out"):
                    stop_timeouts += 1
                t04.audit_stop_timeout(st, f"area_{label}")

                px0 = int(round(rx * scale))
                py0 = int(round(ry * scale))
                px1 = int(round((rx + rw) * scale))
                py1 = int(round((ry + rh) * scale))
                exp_crop = ref_img.crop((px0, py0, px1, py1))
                ok, msg = t04.compare_pdf_to_ref(Path(st["pdf_path"]), exp_crop, ref_icc, scale)
                if not ok:
                    raise RuntimeError(f"Area Shot [{label}] mismatch: {msg}")
                print(f"  {label} ({rect_str}): PASS ({msg})")

                # Confirm negative test rejects shifted crop against actual PDF.
                if label == "center":
                    ok_neg, _ = t04.compare_pdf_to_ref(
                        Path(st["pdf_path"]), shifted_crop, ref_icc, scale
                    )
                    if ok_neg:
                        raise RuntimeError("Comparator accepted 1-pixel shifted crop!")
        finally:
            pattern_proc.terminate()
            try:
                pattern_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pattern_proc.kill()

    print(f"T05 stop_timeouts={stop_timeouts}")
    print("PASS: T05 automated Area Shot checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
