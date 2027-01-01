"""AT09: Verify Share Shot menu, clean ACTION_SEND subjects, scrolling at 360dp/landscape/200% font, Copy text, slow-OCR PDF wait, blank-image status, and 24h export retention."""

from __future__ import annotations

from pathlib import Path
import shlex
import tempfile
import time

import pikepdf
from PIL import Image, ImageDraw, ImageFont

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    clean_pandashot_dir,
    clear_debug_result,
    find_node_center,
    find_sdk_tools,
    get_app_nodes,
    get_layout_windows,
    get_serial,
    list_pandashot_pdfs,
    pull_debug_file,
    push_and_get_uri,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"


def read_clipboard_via_debug(adb: Path, serial: str, tmp: Path, run_id: str) -> str:
    """Bring DebugTestActivity to focus and read ClipboardManager text."""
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
        "read_clipboard",
        "--es",
        "run_id",
        run_id,
    )
    res = wait_for_debug_result(adb, serial, run_id, tmp, timeout_s=20.0)
    if not res.get("ok"):
        raise RuntimeError(f"read_clipboard failed: {res}")
    return str(res.get("clipboard_text") or "")


def wait_for_text(android_cli: Path, serial: str, text: str, timeout_s: float = 25.0) -> list[dict]:
    """Poll UI layout until a node containing exact or substring text appears."""
    deadline = time.monotonic() + timeout_s
    last_windows: list[dict] = []
    while time.monotonic() < deadline:
        last_windows = get_layout_windows(android_cli, serial)
        if find_node_center(last_windows, text_contains=text) is not None:
            return last_windows
        time.sleep(0.6)
    raise RuntimeError(f"Timed out waiting for UI text containing {text!r}")


def scroll_to_and_tap(
    adb: Path,
    serial: str,
    android_cli: Path,
    label: str,
    *,
    max_swipes: int = 6,
) -> None:
    """Scroll downward inside the active modal sheet until `label` is visible, then tap it."""
    size_out = adb_cmd(adb, serial, "shell", "wm", "size").stdout
    # Handle landscape/portrait using actual window bounds from layout or wm size.
    w_px, h_px = 1080, 2400
    for token in size_out.split():
        if "x" in token and token.replace("x", "").isdigit():
            parts = token.split("x")
            w_px, h_px = int(parts[0]), int(parts[1])
    rot_out = adb_cmd(adb, serial, "shell", "settings", "get", "system", "user_rotation", check=False).stdout.strip()
    if rot_out in ("1", "3"):
        w_px, h_px = h_px, w_px

    for _ in range(max_swipes + 1):
        windows = get_layout_windows(android_cli, serial)
        pos = find_node_center(windows, text=label)
        if pos is not None and 20 <= pos[1] <= h_px - 20:
            adb_cmd(adb, serial, "shell", "input", "tap", str(pos[0]), str(pos[1]))
            return
        # Swipe upward inside the bottom sheet area.
        cx = w_px // 2
        adb_cmd(
            adb,
            serial,
            "shell",
            "input",
            "swipe",
            str(cx),
            str(int(h_px * 0.78)),
            str(cx),
            str(int(h_px * 0.30)),
            "400",
        )
        time.sleep(0.8)
    raise RuntimeError(f"Could not scroll to and tap {label!r} inside ShareSheet")


def main() -> int:
    """Run AT09 verification."""
    print("=== AT09: Share Shot Menu, Clean Subject, Scroll, Copy Text, Slow-OCR Wait & Blank Status ===")
    run_cmd(["./gradlew", "--no-daemon", "testDebugUnitTest", "assembleDebug"], cwd=ANDROID_DIR)
    _, adb, _, _, _, android_cli = find_sdk_tools()
    serial = get_serial(adb)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at09_*")

    # Reset display/font/rotation defensively before starting.
    adb_cmd(adb, serial, "shell", "wm", "density", "reset", check=False)
    adb_cmd(adb, serial, "shell", "settings", "put", "system", "font_scale", "1.0", check=False)
    adb_cmd(adb, serial, "shell", "settings", "put", "system", "accelerometer_rotation", "0", check=False)
    adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0", check=False)

    try:
        with tempfile.TemporaryDirectory(prefix="pandashot_at09_") as td:
            tmp = Path(td)

            # Build readable receipt fixture.
            img = Image.new("RGB", (900, 1200), (250, 250, 248))
            d = ImageDraw.Draw(img)
            f = ImageFont.truetype(FONT_PATH, 46)
            for idx, line in enumerate(
                [
                    "PandaShot Receipt",
                    "Coffee House Total 42",
                    "Offline searchable PDF",
                ]
            ):
                d.text((80, 140 + idx * 120), line, fill=(18, 20, 24), font=f)
            receipt_p = tmp / "receipt.png"
            img.save(receipt_p, format="PNG")
            uri_receipt = push_and_get_uri(adb, serial, receipt_p, "ps_at09_receipt.png")

            # 1 (Finding #7): ACTION_SEND with Android verbose subject gets cleaned to "Screen <ts>.pdf".
            before = list_pandashot_pdfs(adb, serial)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb,
                serial,
                "shell",
                "am",
                "start",
                "-n",
                f"{PACKAGE_NAME}/.MainActivity",
                "-a",
                "android.intent.action.SEND",
                "-d",
                uri_receipt,
                "-t",
                "image/png",
                "--eu",
                "android.intent.extra.STREAM",
                uri_receipt,
                "--es",
                "android.intent.extra.SUBJECT",
                shlex.quote("Screenshot (Jan 1, 2027 6-14-16 PM)"),
                "--grant-read-uri-permission",
            )
            wait_for_text(android_cli, serial, "Searchable", timeout_s=30.0)
            new_pdfs = sorted(list_pandashot_pdfs(adb, serial) - before)
            if len(new_pdfs) != 1:
                raise RuntimeError(f"Expected 1 receipt PDF, got {new_pdfs}")
            saved_name = new_pdfs[0]
            if not saved_name.startswith("Screen ") or "Jan 1" in saved_name or "Screenshot" in saved_name:
                raise RuntimeError(f"Finding #7 FAIL: ACTION_SEND subject was not cleaned: {saved_name!r}")
            print(f"Clean ACTION_SEND subject PASS (Finding #7): {saved_name!r}")

            # 2: ShareShotSheet format chips & Copy text to real clipboard.
            w_prev = get_layout_windows(android_cli, serial)
            share_pos = find_node_center(w_prev, text="Share")
            if share_pos is None:
                raise RuntimeError("Share button not found on Preview")
            adb_cmd(adb, serial, "shell", "input", "tap", str(share_pos[0]), str(share_pos[1]))
            w_sheet = wait_for_text(android_cli, serial, "Share Shot", timeout_s=10.0)
            stem = saved_name[:-4]
            if find_node_center(w_sheet, text=f"{stem}.pdf") is None:
                raise RuntimeError("ShareSheet default preview filename missing .pdf")

            for fmt_label, ext in (("PNG", ".png"), ("JPEG", ".jpg"), ("PDF", ".pdf")):
                p = find_node_center(get_layout_windows(android_cli, serial), text=fmt_label)
                if p is None:
                    raise RuntimeError(f"Format chip {fmt_label!r} missing in ShareSheet")
                adb_cmd(adb, serial, "shell", "input", "tap", str(p[0]), str(p[1]))
                time.sleep(0.5)
                ws = get_layout_windows(android_cli, serial)
                if find_node_center(ws, text=f"{stem}{ext}") is None:
                    raise RuntimeError(f"ShareSheet preview filename did not switch to {stem}{ext}")

            copy_pos = find_node_center(get_layout_windows(android_cli, serial), text="Copy text")
            if copy_pos is None:
                raise RuntimeError("Copy text row missing in ShareSheet")
            adb_cmd(adb, serial, "shell", "input", "tap", str(copy_pos[0]), str(copy_pos[1]))
            time.sleep(0.8)
            clip = read_clipboard_via_debug(adb, serial, tmp, "clip_norm")
            if "Receipt" not in clip and "Coffee" not in clip and "Offline" not in clip:
                raise RuntimeError(f"Clipboard text missing expected receipt words: {clip!r}")
            print(f"ShareSheet formats + Copy text PASS: clipboard={clip!r}")

            # 3 (Finding #9): Reach & tap Copy text at 360dp LANDSCAPE and at 200% font scale!
            adb_cmd(adb, serial, "shell", "wm", "density", "480", check=False)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "1", check=False)
            time.sleep(1.5)
            adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
            time.sleep(1.5)
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(1.0)
            w_h = get_layout_windows(android_cli, serial)
            # Reopen receipt Shot if we returned to Home.
            r_pos = find_node_center(w_h, text=saved_name)
            if r_pos is not None:
                adb_cmd(adb, serial, "shell", "input", "tap", str(r_pos[0]), str(r_pos[1]))
                time.sleep(1.5)
            sh_l = find_node_center(get_layout_windows(android_cli, serial), text="Share")
            if sh_l is None:
                scroll_to_and_tap(adb, serial, android_cli, "Share")
            else:
                adb_cmd(adb, serial, "shell", "input", "tap", str(sh_l[0]), str(sh_l[1]))
            wait_for_text(android_cli, serial, "Share Shot", timeout_s=10.0)
            scroll_to_and_tap(adb, serial, android_cli, "Copy text")
            time.sleep(0.6)
            clip_land = read_clipboard_via_debug(adb, serial, tmp, "clip_land")
            if not clip_land:
                raise RuntimeError("Landscape ShareSheet Copy text did not copy text!")
            print("ShareSheet vertical scroll PASS (360dp landscape)")

            # 200% font scale portrait check.
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0", check=False)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "font_scale", "2.0", check=False)
            time.sleep(1.5)
            adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
            time.sleep(1.5)
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(1.0)
            w_h2 = get_layout_windows(android_cli, serial)
            if find_node_center(w_h2, text=saved_name) is not None:
                p2 = find_node_center(w_h2, text=saved_name)
                adb_cmd(adb, serial, "shell", "input", "tap", str(p2[0]), str(p2[1]))
                time.sleep(1.5)
            sh_f = find_node_center(get_layout_windows(android_cli, serial), text="Share")
            if sh_f is None:
                # Scroll Preview down if Share wrapped off-screen at 200% font.
                scroll_to_and_tap(adb, serial, android_cli, "Share")
            else:
                adb_cmd(adb, serial, "shell", "input", "tap", str(sh_f[0]), str(sh_f[1]))
            wait_for_text(android_cli, serial, "Share Shot", timeout_s=10.0)
            scroll_to_and_tap(adb, serial, android_cli, "Copy text")
            time.sleep(0.6)
            clip_200 = read_clipboard_via_debug(adb, serial, tmp, "clip_200")
            if not clip_200:
                raise RuntimeError("200% font ShareSheet Copy text did not copy text!")
            print("ShareSheet vertical scroll PASS (200% font scale)")

            # Restore display metrics before blank-image & probe tests.
            adb_cmd(adb, serial, "shell", "wm", "density", "reset", check=False)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "font_scale", "1.0", check=False)
            time.sleep(1.0)

            # 4 (Finding #8): Blank image shows "No text found" before AND after reopening (never "Searchable").
            blank_img = Image.new("RGB", (400, 600), (255, 255, 255))
            blank_p = tmp / "blank.png"
            blank_img.save(blank_p, format="PNG")
            uri_blank = push_and_get_uri(adb, serial, blank_p, "ps_at09_blank.png")
            before_b = list_pandashot_pdfs(adb, serial)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb,
                serial,
                "shell",
                "am",
                "start",
                "-n",
                f"{PACKAGE_NAME}/.MainActivity",
                "-a",
                "android.intent.action.SEND",
                "-d",
                uri_blank,
                "-t",
                "image/png",
                "--eu",
                "android.intent.extra.STREAM",
                uri_blank,
                "--grant-read-uri-permission",
            )
            w_b1 = wait_for_text(android_cli, serial, "No text found", timeout_s=30.0)
            if find_node_center(w_b1, text_contains="Searchable") is not None:
                raise RuntimeError("Finding #8 FAIL: Blank image claimed Searchable before reopen!")
            blank_pdfs = sorted(list_pandashot_pdfs(adb, serial) - before_b)
            if len(blank_pdfs) != 1:
                raise RuntimeError(f"Expected 1 blank PDF, got {blank_pdfs}")
            blank_name = blank_pdfs[0]
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(1.2)
            b_item = find_node_center(get_layout_windows(android_cli, serial), text=blank_name)
            if b_item is None:
                raise RuntimeError(f"Blank PDF {blank_name!r} missing from Recent Shots")
            adb_cmd(adb, serial, "shell", "input", "tap", str(b_item[0]), str(b_item[1]))
            w_b2 = wait_for_text(android_cli, serial, "No text found", timeout_s=15.0)
            if find_node_center(w_b2, text_contains="Searchable") is not None:
                raise RuntimeError("Finding #8 FAIL: Blank image claimed Searchable after reopen!")
            print("Blank image 'No text found' consistency PASS (Finding #8)")

            # 5 (Findings #4, #12, #13): Staged PDF/PNG/JPEG, FileChannel extraction, slow-OCR share wait & 24h retention.
            clear_debug_result(adb, serial, "sh_probe")
            adb_cmd(
                adb,
                serial,
                "shell",
                "am",
                "start",
                "-n",
                f"{PACKAGE_NAME}/.DebugTestActivity",
                "-d",
                uri_receipt,
                "-t",
                "image/png",
                "--grant-read-uri-permission",
                "--es",
                "mode",
                "share_sheet_probe",
                "--es",
                "run_id",
                "sh_probe",
                "--ez",
                "seed_exports",
                "true",
            )
            pres = wait_for_debug_result(adb, serial, "sh_probe", tmp, timeout_s=60.0)
            if not pres.get("ok") or not pres.get("upgraded"):
                raise RuntimeError(f"share_sheet_probe failed: {pres}")
            if int(pres.get("extracted_words", 0)) < 3:
                raise RuntimeError(f"PdfTextExtractor extracted too few words: {pres}")
            formats = pres.get("formats", [])
            assert isinstance(formats, list) and len(formats) == 3
            for item in formats:
                assert item["has_read_grant"] and item["clip_matches"]
                local_copy = tmp / f"staged_{item['format']}.{item['format'] if item['format'] != 'jpeg' else 'jpg'}"
                pull_debug_file(adb, serial, str(item["copy_name"]), local_copy)
                if item["format"] == "pdf":
                    with pikepdf.open(local_copy) as pdf:
                        assert not pdf.check()
                        assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
                elif item["format"] == "png":
                    assert Image.open(local_copy).size == img.size
                else:
                    assert local_copy.read_bytes().startswith(b"\xff\xd8\xff")
            slow_pdf = tmp / "slow_ocr_share.pdf"
            pull_debug_file(adb, serial, str(pres["slow_share_copy_name"]), slow_pdf)
            with pikepdf.open(slow_pdf) as pdf:
                assert not pdf.check()
                if "3 Tr" not in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1"):
                    raise RuntimeError("Finding #4 FAIL: slow-OCR PDF share did not wait for searchable text!")
            print(
                f"Share staging (PDF/PNG/JPEG) + slow-OCR wait ({pres['slow_share_wait_ms']}ms, 3 Tr) PASS"
            )

            # Force-stop & restart process to test 24h export retention (Finding #13).
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            clear_debug_result(adb, serial, "exp_chk")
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
                "inspect_exports",
                "--es",
                "run_id",
                "exp_chk",
            )
            eres = wait_for_debug_result(adb, serial, "exp_chk", tmp)
            dirs = list(eres.get("exports_dirs") or [])
            if "s_fresh_keep" not in dirs or "s_old_drop" in dirs:
                raise RuntimeError(f"Finding #13 FAIL: unexpected exports retention state: {dirs}")
            print(f"24h export retention PASS (Finding #13): {dirs}")
    finally:
        adb_cmd(adb, serial, "shell", "wm", "density", "reset", check=False)
        adb_cmd(adb, serial, "shell", "settings", "put", "system", "font_scale", "1.0", check=False)
        adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0", check=False)
        adb_cmd(adb, serial, "shell", "settings", "put", "system", "accelerometer_rotation", "1", check=False)

    print("PASS: AT09 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
