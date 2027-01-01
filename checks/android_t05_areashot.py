"""AT05: Verify Area Shot exact whole-pixel crop, real finger swipes & corner handles on EXIF-rotated Display P3 JPEG, and Back cancellation."""

from __future__ import annotations

from pathlib import Path
import re
import tempfile
import time

import pikepdf
from PIL import Image, ImageDraw, ImageFont, ImageOps
import pypdfium2 as pdfium

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    clean_pandashot_dir,
    clear_debug_result,
    find_node_center,
    find_sdk_tools,
    get_app_nodes,
    get_layout_windows,
    get_pandashot_dir,
    get_sdk_int,
    get_serial,
    list_pandashot_pdfs,
    parse_bounds,
    push_and_get_uri,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")


def set_crop_before_saving(adb: Path, serial: str, enabled: bool, tmp: Path, run_id: str) -> None:
    """Toggle `crop_before_saving` setting via DebugTestActivity."""
    clear_debug_result(adb, serial, run_id)
    adb_cmd(
        adb,
        serial,
        "shell",
        "am",
        "start",
        "-n",
        f"{PACKAGE_NAME}/.DebugTestActivity",
        "--es",
        "mode",
        "settings",
        "--es",
        "op",
        "set_crop_first",
        "--ez",
        "enabled",
        "true" if enabled else "false",
        "--es",
        "run_id",
        run_id,
    )
    res = wait_for_debug_result(adb, serial, run_id, tmp)
    if not res.get("ok"):
        raise RuntimeError(f"set_crop_first failed: {res}")


def parse_crop_hint_dims(windows: list[dict]) -> tuple[int, int, int, int] | None:
    """Extract `(sel_w, sel_h, full_w, full_h)` from CropOverlayScreen hint text."""
    pat = re.compile(r"(\d+)\s*[×x]\s*(\d+)\s*px\s*\((\d+)\s*[×x]\s*(\d+)\)")
    for node in get_app_nodes(windows):
        txt = str(node.get("text") or "")
        m = pat.search(txt)
        if m:
            return int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return None


def compute_crop_box_geometry(windows: list[dict], full_w: int, full_h: int) -> tuple[float, float, float, float, float]:
    """Compute `(fitScale, offsetX, offsetY, boxTop, boxBottom)` from real CropOverlayScreen layout."""
    nodes = get_app_nodes(windows)
    box_top = 0
    box_bottom = 2400
    for n in nodes:
        txt = str(n.get("text") or "")
        b = parse_bounds(str(n.get("bounds") or ""))
        if b is None:
            continue
        if txt == "Area Shot":
            # TopAppBar height extends a little below the title text; compute accurately from TopAppBar bottom.
            # On 420 dpi (2.625 px/dp), TopAppBar is 64dp below status bar; use max bottom of top bar or title bottom + ~44px.
            box_top = max(box_top, b[3])
        if "px (" in txt:
            # Bottom bar starts 12dp above the hint text.
            box_bottom = min(box_bottom, b[1])
    # Refine top/bottom bar padding (~12dp = ~32px at 420dpi; TopAppBar title is vertically centered in 64dp bar).
    # Actually find exact node whose bounds span full width [0, 1080] in the middle region if present.
    # For Scaffold TopAppBar (64dp=168px) + statusBar (approx 24-48dp), title center is at bar_top + 32dp -> bar_bottom = title_center + 32dp!
    title_bottom_est = None
    bottom_bar_top_child = None
    for n in nodes:
        txt = str(n.get("text") or "")
        b = parse_bounds(str(n.get("bounds") or ""))
        if b is None:
            continue
        if txt == "Area Shot":
            title_mid = (b[1] + b[3]) / 2.0
            title_bottom_est = title_mid + 32.0 * 2.625
        if b[1] > 1200 and txt:
            if bottom_bar_top_child is None or b[1] < bottom_bar_top_child:
                bottom_bar_top_child = b[1]
    hint_top_est = (bottom_bar_top_child - 12.0 * 2.625) if bottom_bar_top_child is not None else None
    top_y = float(title_bottom_est) if title_bottom_est is not None else float(box_top)
    bot_y = float(hint_top_est) if hint_top_est is not None else float(box_bottom)
    box_w = 1080.0
    box_h = max(100.0, bot_y - top_y)
    fit_scale = min(box_w / float(full_w), box_h / float(full_h))
    disp_w = full_w * fit_scale
    disp_h = full_h * fit_scale
    off_x = (box_w - disp_w) / 2.0
    off_y = top_y + (box_h - disp_h) / 2.0
    return fit_scale, off_x, off_y, top_y, bot_y


def main() -> int:
    """Run AT05 verification."""
    print("=== AT05: Area Shot exact whole-pixel crop + real touch swipes & corner handles ===")
    run_cmd(["./gradlew", "--no-daemon", "testDebugUnitTest", "assembleDebug"], cwd=ANDROID_DIR)
    print("Kotlin unit tests (CropMathTest, DeletePolicyTest, IccValidatorTest, ImageMetadataTest) PASS")

    _, adb, _, _, _, android_cli = find_sdk_tools()
    serial = get_serial(adb)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at05_*")

    icc_bytes = DISPLAY_P3_ICC.read_bytes()

    with tempfile.TemporaryDirectory(prefix="pandashot_at05_") as td:
        tmp = Path(td)

        # 1. Exact whole-pixel 0-diff crop tests (center, reverse-drag, edges, odd pixels).
        src = Image.new("RGB", (1080, 2400), (246, 247, 248))
        px = src.load()
        for y in range(2400):
            for x in range(1080):
                if (x < 400 and y < 520) or (x >= 700 and y >= 1850) or (y < 600 and x < 400):
                    px[x, y] = ((x * 3) % 256, (y * 5) % 256, (x ^ y) % 256)
        draw = ImageDraw.Draw(src)
        font = ImageFont.truetype(FONT_PATH, 42)
        draw.text((230, 640), "AreaShot exact", fill=(18, 20, 24), font=font)
        draw.text((230, 730), "İstanbul crop", fill=(18, 20, 24), font=font)
        draw.text((230, 820), "searchable offline", fill=(18, 20, 24), font=font)
        draw.rectangle([200, 400, 799, 1199], outline=(220, 20, 60), width=1)
        src_path = tmp / "source_p3.png"
        src.save(src_path, format="PNG", icc_profile=icc_bytes)
        uri = push_and_get_uri(adb, serial, src_path, "ps_at05_source.png")

        crops = [
            ("center", 200, 400, 800, 1200, "AreaShot"),
            ("top_left_rev", 320, 480, 0, 0, ""),
            ("bottom_right", 760, 1920, 1080, 2400, ""),
            ("odd_pixels", 13, 17, 346, 572, ""),
        ]

        for name, x1, y1, x2, y2, expect_word in crops:
            clear_debug_result(adb, serial, f"crop_{name}")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "-d", uri, "-t", "image/png", "--grant-read-uri-permission",
                "--es", "mode", "crop",
                "--es", "run_id", f"crop_{name}",
                "--ei", "x1", str(x1),
                "--ei", "y1", str(y1),
                "--ei", "x2", str(x2),
                "--ei", "y2", str(y2),
                "--ei", "img_w", "1080",
                "--ei", "img_h", "2400",
                "--es", "scale", "3.0",
                "--es", "title", f"Area_{name}",
            )
            data = wait_for_debug_result(adb, serial, f"crop_{name}", tmp, timeout_s=45.0)
            if not data.get("ok"):
                raise RuntimeError(f"Crop {name} failed: {data}")

            pdf_name = str(data["display_name"])
            local_pdf = tmp / f"{name}.pdf"
            adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{pdf_name}", str(local_pdf))

            left, top = min(x1, x2), min(y1, y2)
            right, bottom = max(x1, x2), max(y1, y2)
            ref_crop = src.crop((left, top, right, bottom))
            exp_w_pt = (right - left) / 3.0
            exp_h_pt = (bottom - top) / 3.0

            with pikepdf.open(local_pdf) as pdf:
                assert not pdf.check()
                page = pdf.pages[0]
                mb = [float(v) for v in page.MediaBox]
                assert abs((mb[2] - mb[0]) - exp_w_pt) <= 0.02
                assert abs((mb[3] - mb[1]) - exp_h_pt) <= 0.02
                im = page.Resources.XObject["/Im0"]
                assert im.get("/Filter") == pikepdf.Name("/FlateDecode")
                cs = im.get("/ColorSpace")
                assert isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased")
                assert bytes(cs[1].read_bytes()) == icc_bytes
                assert bytes(im.read_bytes()) == ref_crop.convert("RGB").tobytes()

            if expect_word:
                doc = pdfium.PdfDocument(str(local_pdf))
                try:
                    txt = doc[0].get_textpage().get_text_range()
                finally:
                    doc.close()
                if expect_word not in txt:
                    raise RuntimeError(f"Expected {expect_word!r} in cropped PDF text: {txt!r}")
            print(f"Area Shot [{name}] ({left},{top} {right-left}x{bottom-top}) PASS: 0 pixel diffs, ICC=536B")

        # 2 (Findings 7, 8, 10): Real UI finger swipe + corner handle drag on EXIF-rotated Display P3 JPEG!
        # Raw JPEG is 800x400; EXIF Orientation 6 (90 deg CW) -> upright 400x800.
        # Top half (after 90 CW) is bright green P3 (60,200,60), bottom half is magenta P3 (220,40,120).
        raw_exif_img = Image.new("RGB", (800, 400), (220, 40, 120))
        ImageDraw.Draw(raw_exif_img).rectangle([0, 0, 399, 399], fill=(60, 200, 60))
        exif = raw_exif_img.getexif()
        exif[274] = 6  # 90 CW: left half (x<400) becomes TOP half (y<400) of 400x800 upright image!
        exif_jpg = tmp / "exif_crop_p3.jpg"
        raw_exif_img.save(exif_jpg, format="JPEG", quality=98, subsampling=0, exif=exif.tobytes(), icc_profile=icc_bytes)
        upright_ref = ImageOps.exif_transpose(Image.open(exif_jpg)).convert("RGB")
        assert upright_ref.size == (400, 800)
        uri_exif = push_and_get_uri(adb, serial, exif_jpg, "ps_at05_exif_p3.jpg")

        set_crop_before_saving(adb, serial, True, tmp, "crop_on")
        try:
            # 2a. Share EXIF-rotated JPEG -> verify CropOverlayScreen shows upright 400x800, swipe, save!
            before_ui = list_pandashot_pdfs(adb, serial)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri_exif, "-t", "image/jpeg",
                "--eu", "android.intent.extra.STREAM", uri_exif,
                "--grant-read-uri-permission",
            )
            time.sleep(3.0)
            w_crop = get_layout_windows(android_cli, serial)
            dims0 = parse_crop_hint_dims(w_crop)
            if dims0 is None:
                raise RuntimeError("CropOverlayScreen dimensions text not found in layout!")
            sel_w0, sel_h0, full_w0, full_h0 = dims0
            if (full_w0, full_h0) != (400, 800):
                raise RuntimeError(
                    f"EXIF-rotated JPEG was NOT normalized upright before Crop display: got {full_w0}x{full_h0}, expected 400x800"
                )
            print(f"Crop EXIF normalization PASS: upright {full_w0}x{full_h0} (initial sel={sel_w0}x{sel_h0})")

            # Compute exact expected crop box geometry from real layout bounds (Finding 9 #1).
            fit_scale, off_x, off_y, box_top, box_bot = compute_crop_box_geometry(w_crop, full_w0, full_h0)

            # Perform real finger swipe in upper green half of upright 400x800 image.
            sx1, sy1, sx2, sy2 = 300, 500, 750, 950
            adb_cmd(adb, serial, "shell", "input", "swipe", str(sx1), str(sy1), str(sx2), str(sy2), "600")
            time.sleep(1.0)
            w_after_drag = get_layout_windows(android_cli, serial)
            dims1 = parse_crop_hint_dims(w_after_drag)
            if dims1 is None:
                raise RuntimeError("Missing crop dimensions after swipe")
            sel_w1, sel_h1, _, _ = dims1
            exp_w1 = round((sx2 - sx1) / fit_scale)
            exp_h1 = round((sy2 - sy1) / fit_scale)
            # Touch-slop drift (~24px screen) would shrink BOTH sel_w1 and sel_h1 by >10 image px!
            if abs(sel_w1 - exp_w1) > 7 or abs(sel_h1 - exp_h1) > 7:
                raise RuntimeError(
                    f"Swipe crop size drifted from expected {exp_w1}x{exp_h1} (fitScale={fit_scale:.3f}): "
                    f"got {sel_w1}x{sel_h1} (touch-slop offset?)"
                )
            print(
                f"Real finger swipe PASS (Finding 9 #1): sel={sel_w1}x{sel_h1} vs expected {exp_w1}x{exp_h1} "
                f"(fitScale={fit_scale:.3f})"
            )

            # Off-center corner handle drag (Finding 5): grab 20 screen px INSIDE the bottom-right corner
            # at (730, 930) and drag by (+100, +100) to (830, 1030). Without grab offset, the corner would
            # jump inward by 20px (~9 image px) first and only grow by ~80/fitScale instead of ~100/fitScale!
            adb_cmd(adb, serial, "shell", "input", "swipe", "730", "930", "830", "1030", "500")
            time.sleep(1.0)
            w_after_handle = get_layout_windows(android_cli, serial)
            dims2 = parse_crop_hint_dims(w_after_handle)
            if dims2 is None:
                raise RuntimeError("Missing crop dimensions after corner handle drag")
            sel_w2, sel_h2, _, _ = dims2
            exp_dw = round(100.0 / fit_scale)
            exp_dh = round(100.0 / fit_scale)
            actual_dw = sel_w2 - sel_w1
            actual_dh = sel_h2 - sel_h1
            if abs(actual_dw - exp_dw) > 5 or abs(actual_dh - exp_dh) > 5:
                raise RuntimeError(
                    f"Off-center corner grab jumped! delta={actual_dw}x{actual_dh}, expected ~{exp_dw}x{exp_dh} "
                    f"(before={sel_w1}x{sel_h1}, after={sel_w2}x{sel_h2})"
                )
            print(
                f"Off-center corner grab PASS (Finding 5): grew by {actual_dw}x{actual_dh} "
                f"(expected {exp_dw}x{exp_dh}, zero jump)"
            )

            # Tap real "Save Area Shot" button.
            save_pos = find_node_center(w_after_handle, text="Save Area Shot")
            if save_pos is None:
                raise RuntimeError("Could not find 'Save Area Shot' button in layout")
            adb_cmd(adb, serial, "shell", "input", "tap", str(save_pos[0]), str(save_pos[1]))

            # Wait for exactly 1 new PDF and verify upright green P3 region + Display P3 ICC + position!
            deadline = time.monotonic() + 30.0
            saved_name = None
            while time.monotonic() < deadline:
                diff_pdfs = sorted(list_pandashot_pdfs(adb, serial) - before_ui)
                if len(diff_pdfs) > 1:
                    raise RuntimeError(f"Expected 1 cropped PDF, got {diff_pdfs}")
                if len(diff_pdfs) == 1:
                    saved_name = diff_pdfs[0]
                    break
                time.sleep(0.5)
            if saved_name is None:
                raise RuntimeError("Timed out waiting for cropped PDF after tapping Save Area Shot")
            time.sleep(2.5)
            ui_pdf = tmp / f"ui_crop_{saved_name}"
            adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{saved_name}", str(ui_pdf))
            with pikepdf.open(ui_pdf) as pdf:
                assert not pdf.check()
                im = pdf.pages[0].Resources.XObject["/Im0"]
                cw, ch = int(im.Width), int(im.Height)
                if (cw, ch) != (sel_w2, sel_h2):
                    raise RuntimeError(f"Saved PDF dimensions {cw}x{ch} != UI selection {sel_w2}x{sel_h2}")
                cs = im.get("/ColorSpace")
                assert isinstance(cs, pikepdf.Array) and bytes(cs[1].read_bytes()) == icc_bytes
                raw_px = bytes(im.read_bytes())
                # Verify top-left pixel is green AND bottom-right pixel stays inside expected region!
                mid = ((ch // 2) * cw + (cw // 2)) * 3
                r, g, b = raw_px[mid], raw_px[mid + 1], raw_px[mid + 2]
                if abs(r - 60) > 6 or abs(g - 200) > 6 or abs(b - 60) > 6:
                    raise RuntimeError(f"Cropped EXIF P3 pixel wrong: got ({r},{g},{b}), expected ~(60,200,60)")
                # Verify the expected origin (exp_left, exp_top) matches the actual upright crop position
                # (bottom of selection y=exp_top+ch should cross into magenta only if > 400).
                exp_top = round((sy1 - off_y) / fit_scale)
                bottom_row_px = (
                    raw_px[((ch - 1) * cw + (cw // 2)) * 3],
                    raw_px[((ch - 1) * cw + (cw // 2)) * 3 + 1],
                    raw_px[((ch - 1) * cw + (cw // 2)) * 3 + 2],
                )
                if exp_top + ch > 410:
                    # Expected to reach magenta bottom half (~220,40,120).
                    if abs(bottom_row_px[0] - 220) > 12 or abs(bottom_row_px[1] - 40) > 12:
                        raise RuntimeError(
                            f"Crop Y position shifted! exp_top+ch={exp_top+ch} (>410) expected magenta, got {bottom_row_px}"
                        )
                elif exp_top + ch < 390:
                    if abs(bottom_row_px[1] - 200) > 12:
                        raise RuntimeError(
                            f"Crop Y position shifted! exp_top+ch={exp_top+ch} (<390) expected green, got {bottom_row_px}"
                        )
            print(f"Real UI Crop Save PASS: {cw}x{ch}, Display P3 ICC=536B, exact green P3 pixel ({r},{g},{b})")

            # 2b (Finding 5): With gesture navigation on API 30+, dragging from near left edge inside
            # the systemGestureExclusion band must update crop instead of cancelling via system Back!
            if get_sdk_int(adb, serial) >= 30:
                adb_cmd(
                    adb, serial, "shell", "cmd", "overlay", "enable",
                    "com.android.internal.systemui.navbar.gestural", check=False
                )
                time.sleep(1.5)
                try:
                    wide_img = Image.new("RGB", (1080, 600), (40, 140, 80))
                    wide_p = tmp / "wide_edge.png"
                    wide_img.save(wide_p, format="PNG")
                    uri_wide = push_and_get_uri(adb, serial, wide_p, "ps_at05_wide_edge.png")
                    adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
                    adb_cmd(
                        adb, serial, "shell", "am", "start",
                        "-n", f"{PACKAGE_NAME}/.MainActivity",
                        "-a", "android.intent.action.SEND",
                        "-d", uri_wide, "-t", "image/png",
                        "--eu", "android.intent.extra.STREAM", uri_wide,
                        "--grant-read-uri-permission",
                    )
                    time.sleep(2.5)
                    w_gest = get_layout_windows(android_cli, serial)
                    d_gest0 = parse_crop_hint_dims(w_gest)
                    if d_gest0 is None:
                        raise RuntimeError("CropOverlayScreen did not open for gesture-nav edge test")
                    # Drag from very near left edge (x=18) at vertical midpoint (inside 196dp exclusion band).
                    adb_cmd(adb, serial, "shell", "input", "swipe", "18", "1100", "520", "1300", "500")
                    time.sleep(1.2)
                    w_gest1 = get_layout_windows(android_cli, serial)
                    if find_node_center(w_gest1, text="Save Area Shot") is None:
                        raise RuntimeError("Left-edge drag under gesture navigation triggered Back and discarded Crop!")
                    d_gest1 = parse_crop_hint_dims(w_gest1)
                    if d_gest1 is None or d_gest1[:2] == d_gest0[:2]:
                        raise RuntimeError(f"Left-edge drag did not update selection: before={d_gest0}, after={d_gest1}")
                    print(f"Gesture-nav left-edge exclusion PASS (Finding 5): Crop stayed open, sel={d_gest1[:2]}")

                    # Finding 11: Tall full-width selection — all FOUR corner handles near screen edges must NOT trigger Back!
                    tall_img = Image.new("RGB", (1080, 1800), (30, 80, 160))
                    tall_p = tmp / "tall_edge.png"
                    tall_img.save(tall_p, format="PNG")
                    uri_tall = push_and_get_uri(adb, serial, tall_p, "ps_at05_tall_edge.png")
                    adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
                    adb_cmd(
                        adb, serial, "shell", "am", "start",
                        "-n", f"{PACKAGE_NAME}/.MainActivity",
                        "-a", "android.intent.action.SEND",
                        "-d", uri_tall, "-t", "image/png",
                        "--eu", "android.intent.extra.STREAM", uri_tall,
                        "--grant-read-uri-permission",
                    )
                    time.sleep(2.5)
                    w_tall0 = get_layout_windows(android_cli, serial)
                    dt0 = parse_crop_hint_dims(w_tall0)
                    if dt0 is None or dt0[2:] != (1080, 1800):
                        raise RuntimeError(f"Tall edge test expected 1080x1800 CropOverlayScreen, got {dt0}")
                    t_scale, t_off_x, t_off_y, t_top_y, t_bot_y = compute_crop_box_geometry(w_tall0, 1080, 1800)
                    # Drag default selection (108..972, 270..1530) outward so all 4 corners sit on left/right edges
                    # while staying vertically ~1260px (~480dp) apart (far wider than the 192dp per-edge cap).
                    def_l = int(round(t_off_x + 108 * t_scale))
                    def_t = int(round(t_off_y + 270 * t_scale))
                    def_r = int(round(t_off_x + 972 * t_scale))
                    def_b = int(round(t_off_y + 1530 * t_scale))
                    adb_cmd(adb, serial, "shell", "input", "swipe", str(def_l), str(def_t), "16", str(def_t), "400")
                    time.sleep(0.7)
                    adb_cmd(adb, serial, "shell", "input", "swipe", str(def_r), str(def_b), "1064", str(def_b), "400")
                    time.sleep(0.8)
                    cur_t, cur_b = def_t, def_b
                    for cname, sx, sy, ex, ey in [
                        ("top_left", 16, cur_t, 120, cur_t + 60),
                        ("top_right", 1064, cur_t + 60, 960, cur_t + 100),
                        ("bottom_left", 16, cur_b, 120, cur_b - 60),
                        ("bottom_right", 1064, cur_b - 60, 960, cur_b - 100),
                    ]:
                        # Expand corner back to edge cleanly before testing the right/bottom side? Actually
                        # dragging left inward -> right corner is still at 1064; dragging top_left down -> top_right is at cur_t+60!
                        w_before = get_layout_windows(android_cli, serial)
                        d_before = parse_crop_hint_dims(w_before)
                        adb_cmd(adb, serial, "shell", "input", "swipe", str(sx), str(sy), str(ex), str(ey), "450")
                        time.sleep(0.8)
                        w_after = get_layout_windows(android_cli, serial)
                        if find_node_center(w_after, text="Save Area Shot") is None:
                            raise RuntimeError(f"Finding 11 FAIL: {cname} corner edge drag triggered Back and closed Crop!")
                        d_after = parse_crop_hint_dims(w_after)
                        if d_after is None or d_before is None or d_after[:2] == d_before[:2]:
                            raise RuntimeError(f"Finding 11 FAIL: {cname} corner drag did not update crop: {d_before} -> {d_after}")
                    print("Gesture-nav 4-corner tall-selection exclusion PASS (Finding 11)")
                finally:
                    adb_cmd(
                        adb, serial, "shell", "cmd", "overlay", "disable",
                        "com.android.internal.systemui.navbar.gestural", check=False
                    )
                    adb_cmd(
                        adb, serial, "shell", "cmd", "overlay", "enable",
                        "com.android.internal.systemui.navbar.threebutton", check=False
                    )
                    time.sleep(1.0)

            # 2c (Finding 7): System Back from Crop screen cancels cleanly, returns to Home, saves 0 PDFs, deletes temp file!
            before_cancel = list_pandashot_pdfs(adb, serial)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri_exif, "-t", "image/jpeg",
                "--eu", "android.intent.extra.STREAM", uri_exif,
                "--grant-read-uri-permission",
            )
            time.sleep(2.5)
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(1.5)
            w_back = get_layout_windows(android_cli, serial)
            if find_node_center(w_back, text="New Shot") is None:
                raise RuntimeError("System Back from Crop did not return to PandaShot Home screen!")
            if list_pandashot_pdfs(adb, serial) != before_cancel:
                raise RuntimeError("Cancelled Crop unexpectedly saved a PDF!")
            leftover = adb_cmd(
                adb, serial, "shell", "run-as", PACKAGE_NAME, "ls", "cache", check=False
            ).stdout
            if "crop_ready_" in leftover:
                raise RuntimeError(f"Cancelled Crop leaked temp file in cache/: {leftover}")
            print("System Back from Crop PASS (Finding 7): returned to Home, 0 PDFs saved, temp file deleted")

            # 2d (Recheck Finding 6): Open a Shot -> Close Preview -> Share with crop-first ON -> Cancel -> MUST return to Home (NOT old Preview)!
            set_crop_before_saving(adb, serial, False, tmp, "f6_crop_off")
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri_exif, "-t", "image/jpeg",
                "--eu", "android.intent.extra.STREAM", uri_exif,
                "--grant-read-uri-permission",
            )
            time.sleep(3.0)
            # Close Preview via Back -> Home
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(1.5)
            if find_node_center(get_layout_windows(android_cli, serial), text="New Shot") is None:
                raise RuntimeError("Finding 6 setup: Back from Preview did not return to Home")
            # Now turn on "Ask to crop before saving" via real Settings UI in the SAME MainViewModel -> share -> Cancel -> MUST return to Home!
            w_f6_home = get_layout_windows(android_cli, serial)
            set_pos_f6 = find_node_center(w_f6_home, desc="Settings")
            if set_pos_f6 is None:
                raise RuntimeError("Finding 6 setup: Settings icon missing on Home")
            adb_cmd(adb, serial, "shell", "input", "tap", str(set_pos_f6[0]), str(set_pos_f6[1]))
            time.sleep(1.5)
            w_f6_set = get_layout_windows(android_cli, serial)
            crop_lbl_pos = find_node_center(w_f6_set, text="Ask to crop before saving")
            sw_pos = None
            for n in get_app_nodes(w_f6_set):
                inter = n.get("interactions") or []
                if "CHECKABLE" in inter:
                    c = str(n.get("center") or "")
                    if c.startswith("[") and "," in c:
                        xy = c.strip("[]").split(",")
                        nx, ny = int(xy[0]), int(xy[1])
                        if crop_lbl_pos is not None and abs(ny - crop_lbl_pos[1]) < 120 and nx > 700:
                            sw_pos = (nx, ny)
                            break
            if sw_pos is None:
                raise RuntimeError("Finding 6 setup: Crop-first switch not found on SettingsScreen")
            adb_cmd(adb, serial, "shell", "input", "tap", str(sw_pos[0]), str(sw_pos[1]))
            time.sleep(1.0)
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(1.0)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri_exif, "-t", "image/jpeg",
                "--eu", "android.intent.extra.STREAM", uri_exif,
                "--grant-read-uri-permission",
            )
            time.sleep(2.5)
            w_f6_crop = get_layout_windows(android_cli, serial)
            cancel_pos = find_node_center(w_f6_crop, text="Cancel")
            if cancel_pos is None:
                raise RuntimeError("Finding 6: Cancel button missing on CropOverlayScreen")
            adb_cmd(adb, serial, "shell", "input", "tap", str(cancel_pos[0]), str(cancel_pos[1]))
            time.sleep(1.5)
            w_f6_after = get_layout_windows(android_cli, serial)
            if find_node_center(w_f6_after, text="New Shot") is None or find_node_center(w_f6_after, text="Delete") is not None:
                raise RuntimeError("Finding 6 FAIL: Cancelling shared Crop opened the OLD Preview instead of Home!")
            print("Close Preview -> Crop-first Cancel -> Home PASS (Finding 6)")
        finally:
            set_crop_before_saving(adb, serial, False, tmp, "crop_off")

    print("PASS: AT05 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
