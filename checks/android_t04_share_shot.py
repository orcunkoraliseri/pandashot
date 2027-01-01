"""AT04: Verify real ACTION_SEND (1 PDF per share, rotation/theme survival), Quick Settings tile, zero permissions, and bad-input refusal."""

from __future__ import annotations

from pathlib import Path
import re
import tempfile
import time
import unicodedata

import pikepdf
from PIL import Image, ImageDraw, ImageFont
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
    get_serial,
    list_pandashot_pdfs,
    push_and_get_uri,
    run_cmd,
    scan_media_path,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")


def parse_crop_dims(windows: list[dict]) -> tuple[int, int, int, int] | None:
    """Extract `(sel_w, sel_h, full_w, full_h)` from CropOverlayScreen hint text."""
    pat = re.compile(r"(\d+)\s*[×x]\s*(\d+)\s*px\s*\((\d+)\s*[×x]\s*(\d+)\)")
    for node in get_app_nodes(windows):
        txt = str(node.get("text") or "")
        m = pat.search(txt)
        if m:
            return int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return None


def set_crop_first(adb: Path, serial: str, enabled: bool, tmp: Path, run_id: str) -> None:
    """Toggle crop_before_saving via DebugTestActivity."""
    clear_debug_result(adb, serial, run_id)
    adb_cmd(
        adb, serial, "shell", "am", "start",
        "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
        "--es", "mode", "settings",
        "--es", "op", "set_crop_first",
        "--ez", "enabled", "true" if enabled else "false",
        "--es", "run_id", run_id,
    )
    res = wait_for_debug_result(adb, serial, run_id, tmp)
    if not res.get("ok"):
        raise RuntimeError(f"set_crop_first failed: {res}")


def wait_for_exactly_one_searchable_pdf(
    adb: Path,
    serial: str,
    before: set[str],
    out_dir: Path,
    timeout_s: float = 40.0,
) -> Path:
    """Wait for Stage-2 searchable PDF and assert EXACTLY ONE new PDF was created."""
    deadline = time.monotonic() + timeout_s
    last_new: list[str] = []
    while time.monotonic() < deadline:
        now = list_pandashot_pdfs(adb, serial)
        new_files = sorted(now - before)
        last_new = new_files
        if len(new_files) > 1:
            raise RuntimeError(f"Expected exactly 1 new PDF per share, got {len(new_files)}: {new_files}")
        if len(new_files) == 1:
            target_name = new_files[0]
            local = out_dir / f"poll_{target_name}"
            r = adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{target_name}", str(local), check=False)
            if r.returncode == 0 and local.is_file() and local.stat().st_size > 100:
                try:
                    with pikepdf.open(local) as pdf:
                        content = bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
                        if "3 Tr" in content:
                            return local
                except Exception:
                    pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for Stage-2 searchable PDF (new_files={last_new})")


def make_screen(path: Path, width: int, height: int, lines: list[str], icc_bytes: bytes | None) -> Image.Image:
    """Render a synthetic dark-mode screenshot PNG."""
    img = Image.new("RGB", (width, height), (24, 26, 30))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, 40)
    y = 110
    for line in lines:
        draw.text((70, y), line, fill=(244, 246, 248), font=font)
        y += 90
    draw.rectangle([0, 0, width - 1, height - 1], outline=(255, 212, 59), width=1)
    if icc_bytes:
        img.save(path, format="PNG", icc_profile=icc_bytes)
    else:
        img.save(path, format="PNG")
    return img


def verify_pdf(pdf_path: Path, ref_img: Image.Image, ref_icc: bytes | None, expected_words: list[str]) -> None:
    """Verify exact lossless PDF, ICC, 3 Tr, and expected searchable words."""
    with pikepdf.open(pdf_path) as pdf:
        if pdf.check():
            raise RuntimeError(f"pikepdf problems: {pdf.check()}")
        page = pdf.pages[0]
        im = page.Resources.XObject["/Im0"]
        if im.get("/Filter") != pikepdf.Name("/FlateDecode"):
            raise RuntimeError("Not /FlateDecode")
        if ref_icc:
            cs = im.get("/ColorSpace")
            if not (isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased") and bytes(cs[1].read_bytes()) == ref_icc):
                raise RuntimeError("ICC profile mismatch")
        if bytes(im.read_bytes()) != ref_img.convert("RGB").tobytes():
            raise RuntimeError("Raw /Im0 pixel mismatch")
        if "3 Tr" not in bytes(page.Contents.read_bytes()).decode("latin1"):
            raise RuntimeError("Missing 3 Tr invisible text")

    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        text = unicodedata.normalize("NFC", doc[0].get_textpage().get_text_range())
    finally:
        doc.close()
    for w in expected_words:
        if unicodedata.normalize("NFC", w) not in text:
            raise RuntimeError(f"Expected word {w!r} missing from searchable PDF text:\n{text[:400]}")


def main() -> int:
    """Run AT04 verification."""
    print("=== AT04: Share-to-PandaShot, Rotation/Theme Survival, Quick Settings tile ===")
    _, adb, aapt2, _, _, android_cli = find_sdk_tools()
    run_cmd(["./gradlew", "--no-daemon", "assembleDebug"], cwd=ANDROID_DIR)

    xmltree = run_cmd([str(aapt2), "dump", "xmltree", str(APK_PATH), "--file", "AndroidManifest.xml"]).stdout
    if "QuickShotTileService" not in xmltree or "BIND_QUICK_SETTINGS_TILE" not in xmltree:
        raise RuntimeError("QuickShotTileService missing from AndroidManifest.xml")
    if "android.intent.action.SEND" not in xmltree:
        raise RuntimeError("ACTION_SEND intent filter missing from AndroidManifest.xml")
    print("Manifest Quick Settings tile & ACTION_SEND audit PASS")

    serial = get_serial(adb)
    adb_cmd(adb, serial, "uninstall", PACKAGE_NAME, check=False)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at04_*")
    adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)

    icc_bytes = DISPLAY_P3_ICC.read_bytes()

    with tempfile.TemporaryDirectory(prefix="pandashot_at04_") as td:
        tmp = Path(td)

        # 1 (Finding 2 + Recheck Finding 9 #3): Fresh-install ACTION_SEND + rotate & theme toggle DURING active OCR -> EXACTLY 1 PDF & Preview stays open!
        p1 = tmp / "normal.png"
        en_tr_lines = [
            "İstanbul çalışma dağıtım ışık öğrenci",
            "accurate offline searchable document capture",
            "örnek şeffaf üretim güneş bilgisayar",
            "clean vector text layer over original pixels",
            "sağlam hızlı belge yönetimi düzenleme",
            "every screenshot saved locally with zero cloud",
        ]
        img1 = make_screen(p1, 1080, 2400, en_tr_lines, icc_bytes)
        before1 = list_pandashot_pdfs(adb, serial)
        uri1 = push_and_get_uri(adb, serial, p1, "ps_at04_normal.png")
        try:
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri1,
                "-t", "image/png",
                "--eu", "android.intent.extra.STREAM", uri1,
                "--grant-read-uri-permission",
            )
            # Wait briefly for Stage-1 save to land while Stage-2 OCR is STILL RUNNING, then rotate & toggle theme mid-OCR!
            stage1_deadline = time.monotonic() + 12.0
            while time.monotonic() < stage1_deadline:
                if len(list_pandashot_pdfs(adb, serial) - before1) >= 1:
                    break
                time.sleep(0.25)

            # Rotate to landscape, back to portrait, and toggle night mode yes -> no WHILE OCR is running!
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "accelerometer_rotation", "0")
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "1")
            time.sleep(1.5)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0")
            time.sleep(1.5)
            adb_cmd(adb, serial, "shell", "cmd", "uimode", "night", "yes", check=False)
            time.sleep(1.0)
            adb_cmd(adb, serial, "shell", "cmd", "uimode", "night", "no", check=False)
            time.sleep(1.0)

            pdf1 = wait_for_exactly_one_searchable_pdf(adb, serial, before1, tmp)

            after_rot = list_pandashot_pdfs(adb, serial)
            new_after_rot = sorted(after_rot - before1)
            if len(new_after_rot) != 1:
                raise RuntimeError(
                    f"Mid-OCR rotation/theme recreation created duplicate PDFs! expected 1, got {len(new_after_rot)}: {new_after_rot}"
                )
            windows = get_layout_windows(android_cli, serial)
            if find_node_center(windows, text="Delete") is None or find_node_center(windows, text="Area Shot") is None:
                raise RuntimeError("Preview screen did not stay open after mid-OCR rotation and theme toggle!")
        finally:
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0", check=False)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "accelerometer_rotation", "1", check=False)
            adb_cmd(adb, serial, "shell", "cmd", "uimode", "night", "no", check=False)

        verify_pdf(
            pdf1,
            img1,
            icc_bytes,
            ["İstanbul", "çalışma", "örnek", "şeffaf", "üretim", "accurate", "searchable", "offline"],
        )
        print(f"Real ACTION_SEND + mid-OCR rotation/theme survival PASS: 1 PDF ({pdf1.name}), Preview stayed open, 0 diffs, ICC=536B")

        # 1b (Recheck Finding 9 #3 + P1 #1a): Rotate DURING Crop (selection survives) + open 2nd MainActivity in separate task (crop file survives)!
        set_crop_first(adb, serial, True, tmp, "at04_crop_on")
        try:
            before_crop = list_pandashot_pdfs(adb, serial)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri1, "-t", "image/png",
                "--eu", "android.intent.extra.STREAM", uri1,
                "--grant-read-uri-permission",
            )
            time.sleep(2.5)
            adb_cmd(adb, serial, "shell", "input", "swipe", "300", "600", "760", "1200", "500")
            time.sleep(1.0)
            dims_before = parse_crop_dims(get_layout_windows(android_cli, serial))
            if dims_before is None:
                raise RuntimeError("CropOverlayScreen did not open for mid-Crop rotation test")

            adb_cmd(adb, serial, "shell", "settings", "put", "system", "accelerometer_rotation", "0")
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "1")
            time.sleep(1.8)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0")
            time.sleep(1.8)

            dims_after = parse_crop_dims(get_layout_windows(android_cli, serial))
            if dims_after != dims_before:
                raise RuntimeError(f"Mid-Crop rotation lost selection! before={dims_before}, after={dims_after}")
            if list_pandashot_pdfs(adb, serial) != before_crop:
                raise RuntimeError("Mid-Crop rotation unexpectedly saved a PDF!")

            # P1 #1a: Launch a 2nd MainActivity in a separate task -> Task 1's crop_ready_*.png MUST survive!
            cache_before = adb_cmd(adb, serial, "shell", "run-as", PACKAGE_NAME, "ls", "cache", check=False).stdout
            crop_files_before = [line.strip() for line in cache_before.splitlines() if line.strip().startswith("crop_ready_")]
            if not crop_files_before:
                raise RuntimeError(f"Expected crop_ready_ file before 2nd task: {cache_before}")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "-f", "0x10000000",
                "--es", "mode", "launch_main_in_this_task",
                "--es", "run_id", "at04_two_task",
            )
            time.sleep(2.5)
            cache_after = adb_cmd(adb, serial, "shell", "run-as", PACKAGE_NAME, "ls", "cache", check=False).stdout
            if crop_files_before[0] not in cache_after:
                raise RuntimeError(
                    f"P1 #1a FAIL: 2nd MainActivity task deleted Task 1's open crop file {crop_files_before[0]}!"
                )
            print(f"Mid-Crop rotation + 2-task crop survival PASS (P1 #1a): selection={dims_after}, {crop_files_before[0]} survived")
        finally:
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "user_rotation", "0", check=False)
            adb_cmd(adb, serial, "shell", "settings", "put", "system", "accelerometer_rotation", "1", check=False)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME, check=False)
            set_crop_first(adb, serial, False, tmp, "at04_crop_off")

        # 2. Long scrolling 1080x5000 screenshot via REAL ACTION_SEND to MainActivity (exactly 1 new PDF).
        p2 = tmp / "scroll.png"
        scroll_lines = ["scrolling screen capture test"] * 12 + ["güneş öğrenci ağaç bilgisayar"] * 10
        img2 = make_screen(p2, 1080, 5000, scroll_lines, None)
        before2 = list_pandashot_pdfs(adb, serial)
        uri2 = push_and_get_uri(adb, serial, p2, "ps_at04_scroll.png")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.MainActivity",
            "-a", "android.intent.action.SEND",
            "-d", uri2,
            "-t", "image/png",
            "--eu", "android.intent.extra.STREAM", uri2,
            "--grant-read-uri-permission",
        )
        pdf2 = wait_for_exactly_one_searchable_pdf(adb, serial, before2, tmp)
        verify_pdf(pdf2, img2, None, ["scrolling", "capture", "güneş", "bilgisayar"])
        print(f"Real ACTION_SEND [1080x5000 scrolling] PASS: exactly 1 PDF, 0 diffs, searchable ({pdf2.name})")

        # 2b (Recheck Finding 8): Real ACTION_SEND of a 1440x20000 tall JPEG -> succeeds without OOM!
        p_tall = tmp / "tall_1440x20000.jpg"
        tall_img = Image.new("RGB", (1440, 20000), (244, 245, 248))
        tdraw = ImageDraw.Draw(tall_img)
        tdraw.rectangle([0, 0, 1439, 800], fill=(30, 100, 190))
        tdraw.rectangle([0, 19200, 1439, 19999], fill=(190, 60, 50))
        tall_img.save(p_tall, format="JPEG", quality=90)
        before_tall = list_pandashot_pdfs(adb, serial)
        uri_tall = push_and_get_uri(adb, serial, p_tall, "ps_at04_tall.jpg")
        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.MainActivity",
            "-a", "android.intent.action.SEND",
            "-d", uri_tall, "-t", "image/jpeg",
            "--eu", "android.intent.extra.STREAM", uri_tall,
            "--grant-read-uri-permission",
        )
        tall_deadline = time.monotonic() + 60.0
        tall_pdf_name = None
        while time.monotonic() < tall_deadline:
            diff_t = sorted(list_pandashot_pdfs(adb, serial) - before_tall)
            if len(diff_t) == 1:
                tall_pdf_name = diff_t[0]
                break
            time.sleep(0.5)
        if tall_pdf_name is None:
            raise RuntimeError("Real ACTION_SEND of 1440x20000 JPEG did not save a PDF (OOM or failure?)")
        time.sleep(2.0)
        tall_local = tmp / f"tall_{tall_pdf_name}"
        adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{tall_pdf_name}", str(tall_local))
        with pikepdf.open(tall_local) as pdf:
            assert not pdf.check()
            im_t = pdf.pages[0].Resources.XObject["/Im0"]
            assert int(im_t.Width) == 1440 and int(im_t.Height) == 20000
            assert im_t.get("/Filter") == pikepdf.Name("/FlateDecode")
        print(f"Real ACTION_SEND [1440x20000 tall JPEG] PASS (Finding 8): 1 valid lossless PDF ({tall_pdf_name}), 0 OOM")

        # 3 (Recheck Finding 9 #2): Corrupted non-image input via ACTION_SEND MUST render the actual error banner!
        bad = tmp / "corrupted.png"
        bad.write_bytes(b"NOT A REAL PNG IMAGE CONTENT 1234567890")
        before3 = list_pandashot_pdfs(adb, serial)
        bad_remote = "/storage/emulated/0/Download/ps_at04_corrupted.png"
        adb_cmd(adb, serial, "push", str(bad), bad_remote)
        scan_media_path(adb, serial, bad_remote)
        time.sleep(1.0)
        q = adb_cmd(adb, serial, "shell", "content", "query", "--uri", "content://media/external/file", "--projection", "_id:_display_name", check=False).stdout
        m = re.search(r"_id=(\d+),\s*_display_name=ps_at04_corrupted\.png", q)
        bad_uri = f"content://media/external/file/{m.group(1)}" if m else f"file://{bad_remote}"
        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.MainActivity",
            "-a", "android.intent.action.SEND",
            "-d", bad_uri,
            "-t", "image/png",
            "--eu", "android.intent.extra.STREAM", bad_uri,
            "--grant-read-uri-permission",
        )
        err_deadline = time.monotonic() + 8.0
        saw_err_banner = False
        while time.monotonic() < err_deadline:
            windows3 = get_layout_windows(android_cli, serial)
            if find_node_center(windows3, text_contains="Could not read") is not None:
                saw_err_banner = True
                break
            time.sleep(0.5)
        after3 = list_pandashot_pdfs(adb, serial)
        if after3 != before3:
            raise RuntimeError(f"Corrupted input unexpectedly saved a PDF: {after3 - before3}")
        if not saw_err_banner:
            raise RuntimeError("Corrupted input did NOT display 'Could not read' error banner in UI!")
        print("Corrupted ACTION_SEND refusal PASS (Finding 9 #2): 0 files saved, actual error banner displayed")

    dump = adb_cmd(adb, serial, "shell", "dumpsys", "package", PACKAGE_NAME).stdout
    in_rt = False
    for line in dump.splitlines():
        if "runtime permissions:" in line:
            in_rt = True
            continue
        if in_rt:
            if line and not line.startswith("      "):
                in_rt = False
            elif "granted=true" in line:
                raise RuntimeError(f"Unexpected granted runtime permission: {line}")
    print("Zero runtime permissions audit PASS")
    print("PASS: AT04 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
