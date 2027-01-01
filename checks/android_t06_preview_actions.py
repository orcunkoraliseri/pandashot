"""AT06: Verify Post-Shot actions (real Delete button -> Trash on API 30+ / confirm on API 29, SAF folder ops, BackHandler, Rename, Save As, Share, Recent Shots)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import time

import pikepdf
from PIL import Image, ImageDraw

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    clean_pandashot_dir,
    clear_debug_result,
    find_node_center,
    find_sdk_tools,
    get_layout_windows,
    get_sdk_int,
    get_serial,
    list_pandashot_pdfs,
    list_trashed_pdfs,
    pull_debug_file,
    push_and_get_uri,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")


def tap_any_window_text(
    adb: Path,
    serial: str,
    android_cli: Path,
    candidates: list[str],
    *,
    ignore_case: bool = True,
) -> str | None:
    """Find and tap the first matching text/content-desc across ALL active windows (for system DocumentsUI)."""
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


def main() -> int:
    """Run AT06 verification."""
    print("=== AT06: Post-Shot Preview, Real Delete/Trash, SAF Folder & BackHandler ===")
    run_cmd(["./gradlew", "--no-daemon", "testDebugUnitTest", "assembleDebug"], cwd=ANDROID_DIR)
    _, adb, _, _, _, android_cli = find_sdk_tools()
    serial = get_serial(adb)
    sdk_int = get_sdk_int(adb, serial)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at06_*")

    icc_bytes = DISPLAY_P3_ICC.read_bytes()

    with tempfile.TemporaryDirectory(prefix="pandashot_at06_") as td:
        tmp = Path(td)
        img = Image.new("RGB", (540, 960), (24, 96, 180))
        ImageDraw.Draw(img).rectangle([10, 10, 529, 949], outline=(255, 212, 59), width=2)
        src_path = tmp / "actions_p3.png"
        img.save(src_path, format="PNG", icc_profile=icc_bytes)
        uri = push_and_get_uri(adb, serial, src_path, "ps_at06_src.png")

        # 1 (Finding 1 & 10): Real Delete button UI test on MainActivity!
        before_ui = list_pandashot_pdfs(adb, serial)
        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.MainActivity",
            "-a", "android.intent.action.SEND",
            "-d", uri, "-t", "image/png",
            "--eu", "android.intent.extra.STREAM", uri,
            "--grant-read-uri-permission",
        )
        deadline = time.monotonic() + 25.0
        created_name = None
        while time.monotonic() < deadline:
            new_pdfs = sorted(list_pandashot_pdfs(adb, serial) - before_ui)
            if len(new_pdfs) == 1:
                created_name = new_pdfs[0]
                break
            time.sleep(0.4)
        if created_name is None:
            raise RuntimeError("Timed out waiting for Preview PDF in AT06 real-Delete check")
        time.sleep(2.0)

        w_prev = get_layout_windows(android_cli, serial)
        del_btn = find_node_center(w_prev, text="Delete")
        if del_btn is None:
            raise RuntimeError("Real 'Delete' button not found on ShotPreviewScreen")
        adb_cmd(adb, serial, "shell", "input", "tap", str(del_btn[0]), str(del_btn[1]))
        time.sleep(2.0)

        if sdk_int >= 30:
            # On Android 11+ (API 30+), tapping Delete moves owned PDF to MediaStore Trash (IS_TRASHED=1).
            remaining_visible = list_pandashot_pdfs(adb, serial)
            if created_name in remaining_visible:
                raise RuntimeError(f"Deleted PDF {created_name} is still visible in Documents/PandaShot!")
            trashed_files = list_trashed_pdfs(adb, serial)
            if not any(created_name in tf for tf in trashed_files):
                raise RuntimeError(
                    f"Real Delete button did NOT move {created_name} to Trash on API {sdk_int}! "
                    f"trashed_files={trashed_files}"
                )
            # Also confirm MediaStore IS_TRASHED=1 directly via ContentResolver query!
            clear_debug_result(adb, serial, "chk_trash")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "check_trashed",
                "--es", "run_id", "chk_trash",
            )
            tres = wait_for_debug_result(adb, serial, "chk_trash", tmp)
            if int(tres.get("trashed_count", 0)) < 1 or not tres.get("bogus_trash_returned_false"):
                raise RuntimeError(f"MediaStore Trash verification failed on API {sdk_int}: {tres}")
            print(f"Real Delete button -> MediaStore Trash PASS (API {sdk_int}): {trashed_files}, is_trashed=1 verified")
        else:
            # On Android 10 (API 29), tapping Delete MUST show confirmation dialog BEFORE deleting!
            w_dlg = get_layout_windows(android_cli, serial)
            if find_node_center(w_dlg, text="Delete permanently?") is None:
                raise RuntimeError("API 29 Delete did not show permanent-delete confirmation dialog!")
            if created_name not in list_pandashot_pdfs(adb, serial):
                raise RuntimeError("API 29 deleted PDF BEFORE user confirmed the dialog!")
            # Confirm deletion in the AlertDialog (select the dialog window containing "Delete permanently?" or active=True).
            dialog_windows = [
                w for w in w_dlg
                if w.get("package") == PACKAGE_NAME
                and any(n.get("text") == "Delete permanently?" for n in w.get("content", []))
            ]
            if not dialog_windows:
                dialog_windows = [
                    w for w in w_dlg
                    if w.get("package") == PACKAGE_NAME and w.get("active") is True
                ]
            confirm_pos = None
            for w in dialog_windows:
                for n in w.get("content", []):
                    if n.get("text") == "Delete":
                        m_c = n.get("center")
                        if m_c:
                            xy = m_c.strip("[]").split(",")
                            confirm_pos = (int(xy[0]), int(xy[1]))
                            break
                if confirm_pos is not None:
                    break
            if confirm_pos is None:
                raise RuntimeError("Could not find confirm 'Delete' button in API 29 dialog")
            adb_cmd(adb, serial, "shell", "input", "tap", str(confirm_pos[0]), str(confirm_pos[1]))
            time.sleep(2.0)
            if created_name in list_pandashot_pdfs(adb, serial):
                raise RuntimeError("API 29 did not delete PDF after confirming dialog!")
            print("Real Delete button -> explicit confirmation dialog PASS (API 29)")

        # 2 (Finding 7): System Back navigation on Preview -> Home, Settings -> Home, Licenses -> Settings!
        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
        time.sleep(2.0)
        w_home = get_layout_windows(android_cli, serial)
        set_pos = find_node_center(w_home, desc="Settings")
        if set_pos is None:
            raise RuntimeError("Settings icon not found on Home screen")
        adb_cmd(adb, serial, "shell", "input", "tap", str(set_pos[0]), str(set_pos[1]))
        time.sleep(1.5)
        w_set = get_layout_windows(android_cli, serial)
        lic_pos = find_node_center(w_set, text="Open-Source Licenses")
        if lic_pos is None:
            raise RuntimeError("Open-Source Licenses button not found on Settings screen")
        adb_cmd(adb, serial, "shell", "input", "tap", str(lic_pos[0]), str(lic_pos[1]))
        time.sleep(1.5)
        # Back from Licenses -> Settings
        adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
        time.sleep(1.5)
        if find_node_center(get_layout_windows(android_cli, serial), text="Settings") is None:
            raise RuntimeError("Back from Licenses did not return to Settings!")
        # Back from Settings -> Home
        adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
        time.sleep(1.5)
        if find_node_center(get_layout_windows(android_cli, serial), text="New Shot") is None:
            raise RuntimeError("Back from Settings did not return to Home!")
        # Share a Shot -> Preview -> Back from Preview -> Home!
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.MainActivity",
            "-a", "android.intent.action.SEND",
            "-d", uri, "-t", "image/png",
            "--eu", "android.intent.extra.STREAM", uri,
            "--grant-read-uri-permission",
        )
        time.sleep(3.0)
        adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
        time.sleep(1.5)
        if find_node_center(get_layout_windows(android_cli, serial), text="New Shot") is None:
            raise RuntimeError("Back from Preview did not return to Home!")
        print("System BackHandler PASS (Finding 7): Licenses -> Settings -> Home and Preview -> Home")

        # 3 (Finding 4): Custom SAF folder full lifecycle (list in Recent Shots, collision refusal, rename returning NEW URI, no MediaStore Trash, DocumentsContract delete)!
        clear_debug_result(adb, serial, "saf1")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "-d", uri, "-t", "image/png", "--grant-read-uri-permission",
            "--es", "mode", "saf_actions",
            "--es", "run_id", "saf1",
            "--es", "scale", "2.0",
        )
        saf_res = wait_for_debug_result(adb, serial, "saf1", tmp)
        if not saf_res.get("ok"):
            raise RuntimeError(f"SAF folder test failed: {saf_res}")
        if saf_res.get("source") != "SAF_TREE" or saf_res.get("trash_allowed_for_saf"):
            raise RuntimeError(f"SAF delete policy wrong: {saf_res}")
        if not saf_res.get("collision_refused") or not saf_res.get("rename_ok"):
            raise RuntimeError(f"SAF rename/collision failed: {saf_res}")
        if not saf_res.get("uri_changed_on_rename") or not saf_res.get("readable_after_rename") or not saf_res.get("in_recent_after_rename"):
            raise RuntimeError(f"SAF new-URI tracking after rename failed: {saf_res}")
        if not saf_res.get("delete_ok") or not saf_res.get("gone_after_delete"):
            raise RuntimeError(f"SAF delete failed: {saf_res}")
        print(f"SAF custom folder lifecycle PASS (Finding 4): Recent Shots, collision refusal, new-URI rename ('{saf_res['renamed_name']}'), DocumentsContract delete")

        # 3b (Recheck Finding 9 #7): REAL Android SAF folder permission via Settings -> Choose Folder -> DocumentsUI -> ExternalStorageProvider!
        real_saf_dir = "/sdcard/Documents/PandaShotSafReal"
        adb_cmd(
            adb,
            serial,
            "shell",
            f"rm -rf {real_saf_dir} /sdcard/Download/PandaShotSafReal /sdcard/PandaShotSafReal && mkdir -p {real_saf_dir}",
            check=False,
        )
        try:
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
            time.sleep(2.0)
            w_h = get_layout_windows(android_cli, serial)
            set_p = find_node_center(w_h, desc="Settings")
            if set_p is None:
                raise RuntimeError("Settings icon missing before real SAF test")
            adb_cmd(adb, serial, "shell", "input", "tap", str(set_p[0]), str(set_p[1]))
            time.sleep(1.5)
            w_s = get_layout_windows(android_cli, serial)
            ch_p = find_node_center(w_s, text="Choose Folder")
            if ch_p is None:
                raise RuntimeError("Choose Folder button missing on SettingsScreen")
            adb_cmd(adb, serial, "shell", "input", "tap", str(ch_p[0]), str(ch_p[1]))
            time.sleep(2.0)

            # Navigate DocumentsUI to Documents/PandaShotSafReal (or create/pick subfolder) across API 29, 30, 35.
            if sdk_int < 30:
                if tap_any_window_text(adb, serial, android_cli, ["More options"]) is not None:
                    time.sleep(0.8)
                    if tap_any_window_text(adb, serial, android_cli, ["Show internal storage"]) is not None:
                        time.sleep(1.0)
                    else:
                        adb_cmd(adb, serial, "shell", "input", "keyevent", "KEYCODE_BACK", check=False)
                        time.sleep(0.6)
            if tap_any_window_text(adb, serial, android_cli, ["Show roots", "Open navigation drawer"]) is not None:
                time.sleep(1.0)
                if tap_any_window_text(adb, serial, android_cli, ["sdk_gphone64_arm64", "AOSP on ARM64", "Internal storage", "Android SDK built for arm64"]) is not None:
                    time.sleep(1.2)
            if tap_any_window_text(adb, serial, android_cli, ["Documents"]) is not None:
                time.sleep(1.2)
            if tap_any_window_text(adb, serial, android_cli, ["PandaShotSafReal"]) is not None:
                time.sleep(1.2)
            else:
                # If already in Downloads or elsewhere, create a fresh subfolder right in DocumentsUI!
                if tap_any_window_text(adb, serial, android_cli, ["New folder", "Create new folder"]) is not None:
                    time.sleep(1.0)
                    adb_cmd(adb, serial, "shell", "input", "text", "PandaShotSafReal")
                    time.sleep(0.5)
                    tap_any_window_text(adb, serial, android_cli, ["OK"])
                    time.sleep(1.2)
            # Grant folder permission via real DocumentsUI!
            picked = tap_any_window_text(
                adb, serial, android_cli,
                [
                    "USE THIS FOLDER",
                    'ALLOW ACCESS TO "PANDASHOTSAFREAL"',
                    "ALLOW ACCESS TO 'PANDASHOTSAFREAL'",
                    "SELECT",
                    "ALLOW",
                ],
            )
            time.sleep(1.2)
            if picked == "USE THIS FOLDER":
                tap_any_window_text(adb, serial, android_cli, ["ALLOW"])
                time.sleep(1.5)
            else:
                # On API 29, confirm dialog if shown.
                tap_any_window_text(adb, serial, android_cli, ["ALLOW"])
                time.sleep(1.5)

            clear_debug_result(adb, serial, "saf_real_chk")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "settings",
                "--es", "op", "read",
                "--es", "run_id", "saf_real_chk",
            )
            sr_cfg = wait_for_debug_result(adb, serial, "saf_real_chk", tmp)
            tree_str = str(sr_cfg.get("custom_tree_uri", ""))
            persisted_n = int(sr_cfg.get("persisted_uri_count", 0))
            if not tree_str.startswith("content://com.android.externalstorage.documents/tree/") or persisted_n < 1:
                raise RuntimeError(
                    f"Real DocumentsUI SAF folder grant failed! custom_tree_uri={tree_str!r}, persisted={persisted_n}"
                )

            # Share a real Shot through MainActivity -> verify PDF is created via real ExternalStorageProvider!
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri, "-t", "image/png",
                "--eu", "android.intent.extra.STREAM", uri,
                "--grant-read-uri-permission",
            )
            time.sleep(3.5)
            real_saf_files = [
                f.strip()
                for f in adb_cmd(
                    adb, serial, "shell", "find", "/storage/emulated/0", "-maxdepth", "4", "-name", "Screen*.pdf", "-path", "*PandaShotSafReal*", check=False
                ).stdout.splitlines()
                if f.strip().endswith(".pdf")
            ]
            if not real_saf_files:
                raise RuntimeError("Real SAF Share did not create a PDF inside the granted DocumentsUI folder!")
            # Tap real Delete button on Preview -> MUST ask confirmation dialog (SAF never uses MediaStore Trash)!
            w_saf_prev = get_layout_windows(android_cli, serial)
            del_saf_p = find_node_center(w_saf_prev, text="Delete")
            if del_saf_p is None:
                raise RuntimeError("Delete button missing on real SAF Preview screen")
            adb_cmd(adb, serial, "shell", "input", "tap", str(del_saf_p[0]), str(del_saf_p[1]))
            time.sleep(1.5)
            w_saf_dlg = get_layout_windows(android_cli, serial)
            if find_node_center(w_saf_dlg, text="Delete permanently?") is None:
                raise RuntimeError("Real SAF Delete did NOT show confirmation dialog!")
            # Confirm deletion in dialog.
            dlg_win = [
                w for w in w_saf_dlg
                if w.get("package") == PACKAGE_NAME
                and any(n.get("text") == "Delete permanently?" for n in w.get("content", []))
            ]
            conf_xy = None
            for w in dlg_win:
                for n in w.get("content", []):
                    if n.get("text") == "Delete" and n.get("center"):
                        xy = str(n["center"]).strip("[]").split(",")
                        conf_xy = (int(xy[0]), int(xy[1]))
                        break
            if conf_xy is None:
                raise RuntimeError("Confirm Delete button missing in real SAF dialog")
            adb_cmd(adb, serial, "shell", "input", "tap", str(conf_xy[0]), str(conf_xy[1]))
            time.sleep(2.0)
            after_saf_files = [
                f.strip()
                for f in adb_cmd(
                    adb, serial, "shell", "find", "/storage/emulated/0", "-maxdepth", "4", "-name", "Screen*.pdf", "-path", "*PandaShotSafReal*", check=False
                ).stdout.splitlines()
                if f.strip().endswith(".pdf")
            ]
            if after_saf_files:
                raise RuntimeError(f"Real SAF Delete did not remove PDF from disk: {after_saf_files}")
            print(f"Real Android DocumentsUI SAF folder permission PASS (Finding 9 #7): tree={tree_str}, persisted={persisted_n}")
        finally:
            # Reset custom folder back to default and clean test dir.
            clear_debug_result(adb, serial, "saf_real_rst")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "configure_debug_saf_fault",
                "--ez", "enable", "false",
                "--es", "run_id", "saf_real_rst",
            )
            wait_for_debug_result(adb, serial, "saf_real_rst", tmp)
            adb_cmd(
                adb,
                serial,
                "shell",
                f"rm -rf {real_saf_dir} /sdcard/Download/PandaShotSafReal /sdcard/PandaShotSafReal",
                check=False,
            )

        # 3c (Recheck Finding 10): On API 30+, app-owned PDFs in Download/PandaShot (upgraded from Android 10) appear in Recent Shots!
        if sdk_int >= 30:
            clear_debug_result(adb, serial, "dl_a10")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "-d", uri, "-t", "image/png", "--grant-read-uri-permission",
                "--es", "mode", "seed_download_pdf",
                "--es", "run_id", "dl_a10",
            )
            dl_res = wait_for_debug_result(adb, serial, "dl_a10", tmp)
            if not dl_res.get("ok") or not dl_res.get("found_in_recent"):
                raise RuntimeError(f"Finding 10 FAIL: Download/PandaShot PDF missing from Recent Shots on API {sdk_int}: {dl_res}")
            adb_cmd(adb, serial, "shell", "rm", "-rf", "/sdcard/Download/PandaShot", check=False)
            print(f"Android 10 upgrade folder listing PASS (Finding 10): '{dl_res['display_name']}' listed on API {sdk_int}")

        # 4. MediaStore Rename, Save As (PDF/PNG/JPEG), Share intent, and format persistence across restart.
        clear_debug_result(adb, serial, "act1")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "-d", uri, "-t", "image/png", "--grant-read-uri-permission",
            "--es", "mode", "actions",
            "--es", "run_id", "act1",
            "--es", "scale", "2.0",
        )
        res = wait_for_debug_result(adb, serial, "act1", tmp)
        if not res.get("ok"):
            raise RuntimeError(f"Actions test failed: {res}")
        if not res.get("collision_refused"):
            raise RuntimeError("Rename collision was NOT refused!")
        if not res.get("rename_ok") or res.get("renamed_name") != "Clean-Name-Test.pdf":
            raise RuntimeError(f"Rename mismatch: {res}")
        if not res.get("share_ok"):
            raise RuntimeError(f"Share intent check failed: {res}")
        if sdk_int >= 30:
            if not res.get("trashed_ok") or res.get("still_in_recent_after_trash"):
                raise RuntimeError(f"Trash/Recent Shots check failed on API {sdk_int}: {res}")
        else:
            # On API 29, moveOwnedMediaToTrash MUST return false without deleting!
            if res.get("trashed_ok") or not res.get("still_in_recent_after_trash"):
                raise RuntimeError(f"API 29 moveOwnedMediaToTrash unexpectedly deleted file: {res}")
        print("Rename (no-overwrite + sanitize + .pdf), Share intent, and Trash policy PASS")

        pdf_local = tmp / "exp.pdf"
        png_local = tmp / "exp.png"
        jpg_local = tmp / "exp.jpg"
        pull_debug_file(adb, serial, str(res["export_pdf"]), pdf_local)
        pull_debug_file(adb, serial, str(res["export_png"]), png_local)
        pull_debug_file(adb, serial, str(res["export_jpg"]), jpg_local)

        with pikepdf.open(pdf_local) as pdf:
            assert not pdf.check()
            assert bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes()) == img.tobytes()

        png_img = Image.open(png_local)
        if png_img.convert("RGB").tobytes() != img.tobytes():
            raise RuntimeError("Save As PNG pixels differed from exact source /Im0!")
        if png_img.info.get("icc_profile") != icc_bytes:
            raise RuntimeError("Save As PNG did not preserve Display P3 ICC profile!")

        jpg_bytes = jpg_local.read_bytes()
        if not jpg_bytes.startswith(b"\xff\xd8\xff"):
            raise RuntimeError("Save As JPEG does not start with JPEG magic bytes")
        jpg_img = Image.open(jpg_local)
        if jpg_img.size != img.size:
            raise RuntimeError(f"Save As JPEG dimensions mismatch: {jpg_img.size} vs {img.size}")
        print("Save As formats PASS: PDF exact, PNG 0 pixel diffs + Display P3 ICC, JPEG valid")

        # Verify lastExportFormat='png' persists across restart.
        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        clear_debug_result(adb, serial, "fmt_check")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es", "mode", "settings",
            "--es", "op", "read",
            "--es", "run_id", "fmt_check",
        )
        sres = wait_for_debug_result(adb, serial, "fmt_check", tmp)
        if sres.get("last_export_format") != "png":
            raise RuntimeError(f"lastExportFormat did not persist across restart: {sres}")
        print("Save As format persistence across restart PASS (last_export_format='png')")

    print("PASS: AT06 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
