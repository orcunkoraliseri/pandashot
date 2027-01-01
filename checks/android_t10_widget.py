"""AT10: Verify Home-Screen Widget responsive sizes (Pixel 4 5x2 & 4x2), dedicated queue, EN/TR/FR fit, Screenshots folder linking (empty warning, DCIM/Screenshots, dedup, crop cancel, Unlink permission release), concurrent settings, and TransientError vs PermissionLost."""

from __future__ import annotations

from pathlib import Path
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
    get_layout_windows,
    get_pandashot_dir,
    get_sdk_int,
    get_serial,
    list_pandashot_pdfs,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"


def tap_any_window_text(
    adb: Path,
    serial: str,
    android_cli: Path,
    candidates: list[str],
    *,
    ignore_case: bool = True,
) -> str | None:
    """Find and tap the first matching text/content-desc across ALL windows (for DocumentsUI)."""
    windows = get_layout_windows(android_cli, serial)
    for target in candidates:
        for w in windows:
            for n in w.get("content", []):
                txt = str(n.get("text") or "")
                dsc = str(n.get("content-desc") or "")
                matched = (
                    (txt.lower() == target.lower() or dsc.lower() == target.lower())
                    if ignore_case
                    else (txt == target or dsc == target)
                )
                if matched:
                    c = str(n.get("center") or "")
                    if c.startswith("[") and "," in c:
                        xy = c.strip("[]").split(",")
                        adb_cmd(adb, serial, "shell", "input", "tap", xy[0], xy[1])
                        return target
    return None


def grant_folder_via_documents_ui(
    adb: Path,
    serial: str,
    android_cli: Path,
    sdk_int: int,
    parent_name: str,
    target_name: str,
) -> None:
    """Navigate Android DocumentsUI across API 29-35 and grant `parent_name/target_name`."""
    def _doc_items(windows: list[dict]) -> list[tuple[str, str]]:
        return [
            (str(n.get("text") or ""), str(n.get("content-desc") or ""))
            for w in windows
            if "documentsui" in str(w.get("package") or "")
            for n in w.get("content", [])
            if n.get("text") or n.get("content-desc")
        ]

    def _in_folder(windows: list[dict], folder_name: str) -> bool:
        target_low = folder_name.lower()
        for t, _ in _doc_items(windows):
            tl = t.strip().lower()
            if tl == f"files in {target_low}":
                return True
        return False

    time.sleep(2.5)
    # Step up from pre-opened initialUri (e.g. Pictures/Screenshots) or open internal storage root.
    for _ in range(5):
        windows = get_layout_windows(android_cli, serial)
        doc_items = _doc_items(windows)
        if not doc_items:
            time.sleep(0.8)
            continue
        doc_texts = {t.strip().lower() for t, _ in doc_items if t}
        if parent_name.lower() in doc_texts and not _in_folder(windows, parent_name):
            break
        if _in_folder(windows, parent_name):
            break
        if any("show roots" in d.lower() or "open navigation drawer" in d.lower() for _, d in doc_items):
            if tap_any_window_text(adb, serial, android_cli, ["Show roots", "Open navigation drawer"]) is not None:
                time.sleep(1.0)
                tap_any_window_text(
                    adb,
                    serial,
                    android_cli,
                    [
                        "sdk_gphone64_arm64",
                        "AOSP on ARM64",
                        "Internal storage",
                        "Android SDK built for arm64",
                    ],
                )
                time.sleep(1.2)
                continue
        if sdk_int < 30 and any("more options" in d.lower() for _, d in doc_items):
            if "files in" not in " ".join(doc_texts) and "files on" not in " ".join(doc_texts):
                if tap_any_window_text(adb, serial, android_cli, ["More options"]) is not None:
                    time.sleep(0.8)
                    if tap_any_window_text(adb, serial, android_cli, ["Show internal storage"]) is not None:
                        time.sleep(1.0)
                        continue
                    adb_cmd(adb, serial, "shell", "input", "keyevent", "KEYCODE_BACK", check=False)
                    time.sleep(0.6)
        adb_cmd(adb, serial, "shell", "input", "keyevent", "KEYCODE_BACK", check=False)
        time.sleep(1.0)

    # Open parent folder (retry tap up to 2 times in case the first tap landed during transition).
    for _ in range(3):
        windows = get_layout_windows(android_cli, serial)
        if _in_folder(windows, parent_name):
            break
        if tap_any_window_text(adb, serial, android_cli, [parent_name]) is None:
            adb_cmd(adb, serial, "shell", "input", "swipe", "540", "1700", "540", "700", "350")
            time.sleep(0.8)
            tap_any_window_text(adb, serial, android_cli, [parent_name])
        time.sleep(1.5)

    # Wait for and tap target subfolder (scrolling once if needed).
    target_tapped = False
    for attempt in range(3):
        windows = get_layout_windows(android_cli, serial)
        if _in_folder(windows, target_name):
            target_tapped = True
            break
        if tap_any_window_text(adb, serial, android_cli, [target_name]) is not None:
            time.sleep(1.5)
            target_tapped = True
            break
        if attempt == 0:
            adb_cmd(adb, serial, "shell", "input", "swipe", "540", "1700", "540", "700", "350")
        time.sleep(1.0)
    if not target_tapped:
        vis = _doc_items(get_layout_windows(android_cli, serial))[:30]
        raise RuntimeError(f"DocumentsUI could not find folder {parent_name}/{target_name}; visible={vis}")

    picked = tap_any_window_text(
        adb,
        serial,
        android_cli,
        [
            "USE THIS FOLDER",
            f'ALLOW ACCESS TO "{target_name.upper()}"',
            f"ALLOW ACCESS TO '{target_name.upper()}'",
            "SELECT",
            "ALLOW",
        ],
    )
    time.sleep(1.2)
    if picked == "USE THIS FOLDER":
        tap_any_window_text(adb, serial, android_cli, ["ALLOW"])
        time.sleep(1.2)
    else:
        tap_any_window_text(adb, serial, android_cli, ["ALLOW"])
        time.sleep(1.2)


def run_screenshots_probe(adb: Path, serial: str, tmp: Path, op: str, run_id: str) -> dict[str, object]:
    """Run DebugTestActivity screenshots_probe op."""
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
        "screenshots_probe",
        "--es",
        "op",
        op,
        "--es",
        "run_id",
        run_id,
    )
    res = wait_for_debug_result(adb, serial, run_id, tmp)
    if not res.get("ok"):
        raise RuntimeError(f"screenshots_probe({op}) failed: {res}")
    return res


def clear_documents_ui_and_launch_main(adb: Path, serial: str) -> None:
    """Clear any stale DocumentsUI task stack and launch MainActivity cleanly."""
    adb_cmd(adb, serial, "shell", "am", "force-stop", "com.android.documentsui", check=False)
    adb_cmd(adb, serial, "shell", "am", "force-stop", "com.google.android.documentsui", check=False)
    adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME, check=False)
    adb_cmd(
        adb,
        serial,
        "shell",
        "am",
        "start",
        "-n",
        f"{PACKAGE_NAME}/.MainActivity",
        "--activity-clear-task",
    )


def wait_for_node_center(
    android_cli: Path,
    serial: str,
    *,
    text: str | None = None,
    desc: str | None = None,
    timeout_s: float = 12.0,
) -> tuple[int, int]:
    """Poll layout until a node matching text/desc appears."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        pos = find_node_center(get_layout_windows(android_cli, serial), text=text, desc=desc)
        if pos is not None:
            return pos
        time.sleep(0.6)
    raise RuntimeError(f"Timed out waiting for node text={text!r} desc={desc!r}")


def scroll_settings_to_text(adb: Path, serial: str, android_cli: Path, text: str) -> tuple[int, int]:
    """Scroll SettingsScreen until `text` is visible and return its center."""
    for _ in range(6):
        pos = find_node_center(get_layout_windows(android_cli, serial), text=text)
        if pos is not None:
            return pos
        adb_cmd(adb, serial, "shell", "input", "swipe", "540", "1800", "540", "700", "350")
        time.sleep(0.8)
    raise RuntimeError(f"Could not find {text!r} on SettingsScreen")


def main() -> int:
    """Run AT10 verification."""
    print("=== AT10: Home-Screen Widget & Screenshots Folder Link Verification ===")
    run_cmd(["./gradlew", "--no-daemon", "testDebugUnitTest", "assembleDebug"], cwd=ANDROID_DIR)
    _, adb, _, _, _, android_cli = find_sdk_tools()
    serial = get_serial(adb)
    sdk_int = get_sdk_int(adb, serial)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial)

    empty_dir = "/sdcard/Documents/PS_Empty_SS"
    dcim_ss_dir = "/sdcard/DCIM/Screenshots"
    dcim_shot_name = "Screenshot_20270101-190000_Chrome.png"
    dcim_shot_path = f"{dcim_ss_dir}/{dcim_shot_name}"

    try:
        with tempfile.TemporaryDirectory(prefix="pandashot_at10_") as td:
            tmp = Path(td)

            # 1 (Findings #1, #12): Real RemoteViews inflation/measurement at Pixel 4 5x2 & 4x2 + widgetExecutor independence.
            clear_debug_result(adb, serial, "w_probe")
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
                "widget_probe",
                "--es",
                "run_id",
                "w_probe",
            )
            wres = wait_for_debug_result(adb, serial, "w_probe", tmp, timeout_s=30.0)
            if not wres.get("ok"):
                raise RuntimeError(f"widget_probe failed: {wres}")
            if not wres.get("widget_exec_ok") or int(wres.get("widget_exec_wait_ms", 9999)) > 1000:
                raise RuntimeError(f"Finding #12 FAIL: widgetExecutor stalled behind ioExecutor: {wres}")
            layouts = list(wres.get("layouts") or [])
            if len(layouts) < 8:
                raise RuntimeError(f"Expected >= 8 widget layout checks, got {len(layouts)}")
            for row in layouts:
                if row["convert_ellipsized"] or row["pick_ellipsized"]:
                    raise RuntimeError(f"Widget button text ellipsized: {row}")
                if row["case"].endswith("_port"):
                    if not row["latest_visible"] or not row["share_visible"] or int(row["share_w"]) <= 0:
                        raise RuntimeError(f"Finding #1 FAIL: Portrait widget hid Latest/Share: {row}")
                if row["case"] == "pixel4_5x2_port" and row["tier"] != "FULL":
                    raise RuntimeError(f"Expected FULL tier for Pixel 4 5x2 portrait, got {row}")
                if row["case"] in ("common_5x2_port", "compact_4x2_port") and row["tier"] != "MEDIUM":
                    raise RuntimeError(f"Expected MEDIUM tier for 150-160dp portrait, got {row}")
            print(f"Widget responsive layouts ({len(layouts)} cases) & dedicated queue ({wres['widget_exec_wait_ms']}ms) PASS")

            # 2 (Findings #2, #5, #6): Concurrent AppSettings.update, TransientError vs PermissionLost, OEM defaults.
            race = run_screenshots_probe(adb, serial, tmp, "concurrent_settings_update", "ss_race")
            if (
                race.get("screenshots_tree_uri") != "content://test/screenshots_race"
                or race.get("last_export_format") != "jpeg"
            ):
                raise RuntimeError(f"Finding #5 FAIL: concurrent update lost a field: {race}")
            print("Concurrent AppSettings.update across windows PASS (Finding #5)")

            terr = run_screenshots_probe(adb, serial, tmp, "transient_vs_perm_lost", "ss_err")
            if not terr.get("transient_is_expected") or not terr.get("permission_is_expected"):
                raise RuntimeError(f"Finding #6 FAIL: error classification wrong: {terr}")
            print("TransientError vs PermissionLost classification PASS (Finding #6)")

            oem = run_screenshots_probe(adb, serial, tmp, "persisted_uris", "ss_oem")
            if not str(oem["samsung_uri"]).endswith("DCIM%2FScreenshots") or not str(oem["xiaomi_uri"]).endswith("DCIM%2FScreenshots"):
                raise RuntimeError(f"Finding #2 FAIL: OEM default URI wrong: {oem}")
            if not str(oem["pixel_uri"]).endswith("Pictures%2FScreenshots"):
                raise RuntimeError(f"Finding #2 FAIL: Pixel default URI wrong: {oem}")
            print("OEM initial Screenshots folder URIs PASS (Finding #2)")

            # 3 (Finding #2): Link empty folder via real DocumentsUI -> verify empty warning -> Unlink releases permission!
            adb_cmd(adb, serial, "shell", f"rm -rf {empty_dir} && mkdir -p {empty_dir}", check=False)
            clear_documents_ui_and_launch_main(adb, serial)
            set_pos = wait_for_node_center(android_cli, serial, desc="Settings")
            adb_cmd(adb, serial, "shell", "input", "tap", str(set_pos[0]), str(set_pos[1]))
            time.sleep(1.5)
            link_pos = scroll_settings_to_text(adb, serial, android_cli, "Link Screenshots Folder")
            adb_cmd(adb, serial, "shell", "input", "tap", str(link_pos[0]), str(link_pos[1]))
            grant_folder_via_documents_ui(adb, serial, android_cli, sdk_int, "Documents", "PS_Empty_SS")

            deadline = time.monotonic() + 12.0
            saw_empty_warn = False
            while time.monotonic() < deadline:
                ws = get_layout_windows(android_cli, serial)
                if find_node_center(ws, text_contains="no screenshots were found") is not None:
                    saw_empty_warn = True
                    break
                time.sleep(0.5)
            if not saw_empty_warn:
                raise RuntimeError("Finding #2 FAIL: Empty linked folder did not show warning in Settings!")
            print("Empty Screenshots folder warning PASS (Finding #2)")

            # Unlink empty folder and verify persistedUriPermissions no longer contains PS_Empty_SS (Finding #6).
            unlink_pos = scroll_settings_to_text(adb, serial, android_cli, "Unlink")
            adb_cmd(adb, serial, "shell", "input", "tap", str(unlink_pos[0]), str(unlink_pos[1]))
            time.sleep(1.0)
            after_empty_unlink = run_screenshots_probe(adb, serial, tmp, "persisted_uris", "ss_perm_e")
            if any("PS_Empty_SS" in str(p["uri"]) for p in list(after_empty_unlink["persisted"])):
                raise RuntimeError(f"Finding #6 FAIL: Unlink kept PS_Empty_SS permission: {after_empty_unlink}")
            print("Unlink released empty folder permission PASS (Finding #6)")

            # 4 (Finding #2, #10): Screenshot ONLY in DCIM/Screenshots -> link -> Convert Latest -> dedup -> cancel crop -> open/share -> Unlink!
            shot_img = Image.new("RGB", (900, 1200), (252, 252, 250))
            d = ImageDraw.Draw(shot_img)
            f = ImageFont.truetype(FONT_PATH, 46)
            d.text((70, 150), "Widget Chrome Receipt", fill=(20, 22, 24), font=f)
            d.text((70, 270), "Total amount 42 EUR", fill=(20, 22, 24), font=f)
            shot_local = tmp / dcim_shot_name
            shot_img.save(shot_local, format="PNG")
            adb_cmd(adb, serial, "shell", f"mkdir -p {dcim_ss_dir} && rm -f {dcim_shot_path}", check=False)
            adb_cmd(adb, serial, "push", str(shot_local), dcim_shot_path)

            clear_documents_ui_and_launch_main(adb, serial)
            set_pos2 = wait_for_node_center(android_cli, serial, desc="Settings")
            adb_cmd(adb, serial, "shell", "input", "tap", str(set_pos2[0]), str(set_pos2[1]))
            time.sleep(1.5)
            link_pos2 = scroll_settings_to_text(adb, serial, android_cli, "Link Screenshots Folder")
            adb_cmd(adb, serial, "shell", "input", "tap", str(link_pos2[0]), str(link_pos2[1]))
            grant_folder_via_documents_ui(adb, serial, android_cli, sdk_int, "DCIM", "Screenshots")
            time.sleep(1.0)
            perm_linked = run_screenshots_probe(adb, serial, tmp, "persisted_uris", "ss_perm_d")
            dcim_matches = [
                str(p["uri"])
                for p in list(perm_linked["persisted"])
                if str(p["uri"]).endswith("primary%3ADCIM%2FScreenshots")
            ]
            if not dcim_matches:
                raise RuntimeError(f"DCIM/Screenshots permission not persisted: {perm_linked}")
            linked_dcim_uri = dcim_matches[0]

            before_conv = list_pandashot_pdfs(adb, serial)
            adb_cmd(
                adb,
                serial,
                "shell",
                "am",
                "start",
                "-n",
                f"{PACKAGE_NAME}/.MainActivity",
                "--es",
                "extra_widget_action",
                "convert_latest",
            )
            deadline = time.monotonic() + 30.0
            converted_name = None
            while time.monotonic() < deadline:
                ws = get_layout_windows(android_cli, serial)
                if find_node_center(ws, text_contains="Searchable") is not None:
                    diff = sorted(list_pandashot_pdfs(adb, serial) - before_conv)
                    if len(diff) == 1:
                        converted_name = diff[0]
                        break
                time.sleep(0.5)
            if converted_name is None or not converted_name.startswith("Chrome "):
                raise RuntimeError(f"Convert Latest failed or wrong name: {converted_name!r}, all={list_pandashot_pdfs(adb, serial)}")
            pulled = tmp / "widget_conv.pdf"
            adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{converted_name}", str(pulled))
            with pikepdf.open(pulled) as pdf:
                assert not pdf.check()
                assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
            print(f"DCIM/Screenshots Convert Latest PASS: {converted_name!r}")

            # Second Convert Latest MUST open existing Shot without creating a duplicate PDF (Finding #10)!
            adb_cmd(
                adb,
                serial,
                "shell",
                "am",
                "start",
                "-n",
                f"{PACKAGE_NAME}/.MainActivity",
                "--es",
                "extra_widget_action",
                "convert_latest",
            )
            deadline = time.monotonic() + 12.0
            saw_dedup = False
            while time.monotonic() < deadline:
                if find_node_center(get_layout_windows(android_cli, serial), text_contains="already converted") is not None:
                    saw_dedup = True
                    break
                time.sleep(0.5)
            after_dedup = list_pandashot_pdfs(adb, serial) - before_conv
            if not saw_dedup or len(after_dedup) != 1:
                raise RuntimeError(f"Finding #10 FAIL: dedup saw_notice={saw_dedup}, pdfs={after_dedup}")
            print("Convert Latest deduplication PASS (Finding #10)")

            # Tap Convert Latest while CropOverlayScreen is open -> cancels crop & deletes crop_ready_*.png!
            clear_debug_result(adb, serial, "c_on")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "settings", "--es", "op", "set_crop_first", "--ez", "enabled", "true",
                "--es", "run_id", "c_on",
            )
            wait_for_debug_result(adb, serial, "c_on", tmp)
            # Open Area Shot on current Preview (no extra Share needed) OR trigger crop-first via Convert Latest?
            # Open Area Shot from Preview directly creates crop_src_*.png, then firing Convert Latest cancels it!
            area_p = find_node_center(get_layout_windows(android_cli, serial), text="Area Shot")
            if area_p is not None:
                adb_cmd(adb, serial, "shell", "input", "tap", str(area_p[0]), str(area_p[1]))
                time.sleep(1.5)
            else:
                adb_cmd(
                    adb, serial, "shell", "am", "start",
                    "-n", f"{PACKAGE_NAME}/.MainActivity",
                    "--es", "extra_widget_action", "convert_latest",
                )
                time.sleep(1.5)
            # Now turn crop-first off and fire Convert Latest -> must cancel active crop and clean cache file!
            clear_debug_result(adb, serial, "c_off")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "settings", "--es", "op", "set_crop_first", "--ez", "enabled", "false",
                "--es", "run_id", "c_off",
            )
            wait_for_debug_result(adb, serial, "c_off", tmp)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "--es", "extra_widget_action", "convert_latest",
            )
            time.sleep(2.0)
            cache_ls = adb_cmd(adb, serial, "shell", "run-as", PACKAGE_NAME, "ls", "cache", check=False).stdout
            if "crop_src_" in cache_ls or "crop_ready_" in cache_ls:
                raise RuntimeError(f"Finding #10 FAIL: crop temp file leaked after Convert Latest: {cache_ls}")
            print("Convert Latest cancels open crop & cleans temp file PASS (Finding #10)")

            # Also verify EXTRA_OPEN_SHOT_URI and EXTRA_OPEN_SHOT_SHARE open Preview and ShareSheet!
            import re as _re
            query_uris = ["content://media/external/file"]
            if sdk_int < 30:
                query_uris.insert(0, "content://media/external/downloads")
            shot_uri_val = None
            pat_row = _re.compile(rf"_id=(\d+),\s*_display_name={_re.escape(converted_name)}(?:,|$)")
            for q_uri in query_uris:
                q_out = adb_cmd(
                    adb, serial, "shell", "content", "query",
                    "--uri", q_uri,
                    "--projection", "_id:_display_name",
                    check=False,
                ).stdout
                for line in q_out.splitlines():
                    m_id = pat_row.search(line)
                    if m_id:
                        shot_uri_val = f"{q_uri}/{m_id.group(1)}"
                        break
                if shot_uri_val:
                    break
            if not shot_uri_val:
                raise RuntimeError(f"Could not find MediaStore URI for converted PDF {converted_name!r}")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "--es", "extra_open_shot_uri", shot_uri_val,
            )
            time.sleep(1.8)
            w_op = get_layout_windows(android_cli, serial)
            if find_node_center(w_op, text="Open") is None or find_node_center(w_op, text="Share") is None:
                raise RuntimeError("EXTRA_OPEN_SHOT_URI did not open Preview screen")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "--es", "extra_open_shot_uri", shot_uri_val,
                "--ez", "extra_open_shot_share", "true",
            )
            time.sleep(1.8)
            if find_node_center(get_layout_windows(android_cli, serial), text="Share Shot") is None:
                raise RuntimeError("EXTRA_OPEN_SHOT_SHARE did not open ShareShotSheet")
            adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
            time.sleep(0.8)
            print("Widget open-latest & direct-share intents PASS")

            # Final Unlink via Settings UI -> confirm DCIM/Screenshots permission released!
            clear_documents_ui_and_launch_main(adb, serial)
            set_pos3 = wait_for_node_center(android_cli, serial, desc="Settings")
            adb_cmd(adb, serial, "shell", "input", "tap", str(set_pos3[0]), str(set_pos3[1]))
            time.sleep(1.5)
            unlink_pos2 = scroll_settings_to_text(adb, serial, android_cli, "Unlink")
            adb_cmd(adb, serial, "shell", "input", "tap", str(unlink_pos2[0]), str(unlink_pos2[1]))
            time.sleep(1.0)
            after_dcim_unlink = run_screenshots_probe(adb, serial, tmp, "persisted_uris", "ss_perm_d2")
            if any(str(p["uri"]) == linked_dcim_uri for p in list(after_dcim_unlink["persisted"])):
                raise RuntimeError(f"Finding #6 FAIL: Unlink kept DCIM/Screenshots permission: {after_dcim_unlink}")
            print("Unlink released DCIM/Screenshots permission PASS (Finding #6)")
    finally:
        adb_cmd(adb, serial, "shell", "am", "force-stop", "com.android.documentsui", check=False)
        adb_cmd(adb, serial, "shell", "am", "force-stop", "com.google.android.documentsui", check=False)
        adb_cmd(adb, serial, "shell", f"rm -rf {empty_dir} {dcim_shot_path}", check=False)
        clear_debug_result(adb, serial, "at10_rst")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es", "mode", "settings", "--es", "op", "set_crop_first", "--ez", "enabled", "false",
            "--es", "run_id", "at10_rst",
            check=False,
        )
        time.sleep(1.0)

    print("PASS: AT10 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
