"""AT07: Verify Settings, live EN/TR/FR switching, 360dp bounds on EVERY screen, localized errors, dark mode, SAF unsaved/ recovery, and corrupted settings fallback."""

from __future__ import annotations

from pathlib import Path
import statistics
import tempfile
import time

from PIL import Image, ImageDraw

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    assert_app_layout_bounds,
    clean_pandashot_dir,
    clear_debug_result,
    find_node_center,
    find_sdk_tools,
    get_layout_windows,
    get_sdk_int,
    get_serial,
    push_and_get_uri,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"


def run_settings_op(
    adb: Path,
    serial: str,
    run_id: str,
    op: str,
    tmp: Path,
    extra_args: list[str] | None = None,
) -> dict[str, object]:
    """Invoke DebugTestActivity settings op and return JSON result."""
    clear_debug_result(adb, serial, run_id)
    cmd = [
        "shell", "am", "start",
        "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
        "--es", "mode", "settings",
        "--es", "op", op,
        "--es", "run_id", run_id,
    ]
    if extra_args:
        cmd.extend(extra_args)
    adb_cmd(adb, serial, *cmd)
    return wait_for_debug_result(adb, serial, run_id, tmp)


def set_dark_mode(adb: Path, serial: str, android_cli: Path, enabled: bool) -> None:
    """Enable or disable system Dark theme across API 29–35."""
    if get_sdk_int(adb, serial) >= 30:
        adb_cmd(adb, serial, "shell", "cmd", "uimode", "night", "yes" if enabled else "no", check=False)
        return

    def _is_dark() -> bool:
        return (
            adb_cmd(adb, serial, "shell", "settings", "get", "secure", "ui_night_mode", check=False)
            .stdout.strip()
            == "2"
        )

    def _tap_text(target: str, *, ignore_case: bool = False) -> bool:
        windows = get_layout_windows(android_cli, serial)
        for w in windows:
            for n in w.get("content", []):
                txt = str(n.get("text") or "")
                matched = txt.lower() == target.lower() if ignore_case else txt == target
                if matched:
                    c = str(n.get("center") or "")
                    if c.startswith("[") and "," in c:
                        xy = c.strip("[]").split(",")
                        adb_cmd(adb, serial, "shell", "input", "tap", xy[0], xy[1])
                        return True
        return False

    if _is_dark() == enabled:
        return
    # On Android 10 (API 29), `cmd uimode night` is a no-op outside car mode; toggle via Display Settings.
    adb_cmd(adb, serial, "shell", "am", "force-stop", "com.android.settings", check=False)
    adb_cmd(adb, serial, "shell", "am", "start", "-a", "android.settings.DISPLAY_SETTINGS")
    time.sleep(1.5)
    _tap_text("Dark theme")
    time.sleep(1.0)
    if _tap_text("GOT IT", ignore_case=True):
        time.sleep(1.0)
    if _is_dark() != enabled:
        _tap_text("Dark theme")
        time.sleep(1.2)
    if _is_dark() != enabled:
        raise RuntimeError(f"Failed to set Android 10 Dark theme to {enabled} (ui_night_mode still {_is_dark()})")


def main() -> int:
    """Run AT07 verification."""
    print("=== AT07: Settings, Every-Screen 360dp Bounds (EN/TR/FR), Localized Errors, Dark Mode & Recovery ===")
    _, adb, _, _, _, android_cli = find_sdk_tools()
    run_cmd(["./gradlew", "--no-daemon", "assembleDebug"], cwd=ANDROID_DIR)
    serial = get_serial(adb)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at07_*")

    # Enforce 360dp narrow phone width (1080px @ 480dpi = 360dp) and always restore in finally.
    adb_cmd(adb, serial, "shell", "wm", "density", "480", check=False)
    try:
        with tempfile.TemporaryDirectory(prefix="pandashot_at07_") as td:
            tmp = Path(td)

            # Seed one image for Preview & Crop checks across all 3 locales.
            img = Image.new("RGB", (400, 600), (15, 45, 90))
            ImageDraw.Draw(img).rectangle([20, 20, 380, 580], outline=(255, 212, 59), width=3)
            p_img = tmp / "at07_sample.png"
            img.save(p_img, format="PNG")
            uri = push_and_get_uri(adb, serial, p_img, "ps_at07_sample.png")

            # 1 (Findings 10 & 11): Live EN/TR/FR switching, persistence, localized errors, and 360dp bounds on ALL 5 screens!
            lang_specs = [
                {
                    "code": "tr",
                    "ocr": "tur+eng+fra",
                    "home": ["Yeni Çekim", "Son Çekimler"],
                    "settings_desc": "Ayarlar",
                    "settings": ["Ayarlar", "Dil", "Açık Kaynak Lisansları"],
                    "licenses_btn": "Açık Kaynak Lisansları",
                    "licenses": ["Açık Kaynak Lisansları"],
                    "preview": ["Aç", "Paylaş", "Alan Çekimi", "Farklı Kaydet", "Yeniden Adlandır", "Sil"],
                    "area_btn": "Alan Çekimi",
                    "crop": ["Alan Çekimi", "Alanı Kaydet", "İptal"],
                    "err_exists_needle": "zaten var",
                    "err_ocr_needle": "metin okunamadı",
                },
                {
                    "code": "fr",
                    "ocr": "fra+eng+tur",
                    "home": ["Nouvelle capture", "Captures récentes"],
                    "settings_desc": "Paramètres",
                    "settings": ["Paramètres", "Langue", "Licences open source"],
                    "licenses_btn": "Licences open source",
                    "licenses": ["Licences open source"],
                    "preview": ["Ouvrir", "Partager", "Zone", "Enregistrer sous", "Renommer", "Supprimer"],
                    "area_btn": "Zone",
                    "crop": ["Zone", "Enregistrer la zone", "Annuler"],
                    "err_exists_needle": "existe déjà",
                    "err_ocr_needle": "échec de la lecture",
                },
                {
                    "code": "en",
                    "ocr": "eng+tur+fra",
                    "home": ["New Shot", "Recent Shots"],
                    "settings_desc": "Settings",
                    "settings": ["Settings", "Language", "Open-Source Licenses"],
                    "licenses_btn": "Open-Source Licenses",
                    "licenses": ["Open-Source Licenses"],
                    "preview": ["Open", "Share", "Area Shot", "Save As", "Rename", "Delete"],
                    "area_btn": "Area Shot",
                    "crop": ["Area Shot", "Save Area Shot", "Cancel"],
                    "err_exists_needle": "already exists",
                    "err_ocr_needle": "text reading failed",
                },
            ]

            for spec in lang_specs:
                code = str(spec["code"])
                res = run_settings_op(adb, serial, f"lang_{code}", "set_lang", tmp, ["--es", "lang", code])
                if not res.get("ok") or res.get("ocr_lang_spec") != spec["ocr"]:
                    raise RuntimeError(f"Language switch {code} wrong: {res}")

                # Check localized error strings in this locale (no English leaks in TR/FR!).
                # Wait briefly for AppCompatDelegate locale update to settle, then force-stop and check in fresh process.
                time.sleep(0.8)
                adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
                # Launch MainActivity once so AppCompat applies persisted locale cleanly!
                adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
                time.sleep(2.5)

                # Screen 1: HOME @ 360dp
                w_home = get_layout_windows(android_cli, serial)
                n_home = assert_app_layout_bounds(w_home, list(spec["home"]), screen_w=1080)

                # Screen 2: SETTINGS @ 360dp
                set_pos = find_node_center(w_home, desc=str(spec["settings_desc"]))
                if set_pos is None:
                    raise RuntimeError(f"[{code}] Settings icon ({spec['settings_desc']}) missing on Home")
                adb_cmd(adb, serial, "shell", "input", "tap", str(set_pos[0]), str(set_pos[1]))
                time.sleep(1.5)
                w_set = get_layout_windows(android_cli, serial)
                n_set = assert_app_layout_bounds(w_set, list(spec["settings"]), screen_w=1080)

                # Screen 3: LICENSES @ 360dp
                lic_pos = find_node_center(w_set, text=str(spec["licenses_btn"]))
                if lic_pos is None:
                    raise RuntimeError(f"[{code}] Licenses button missing on Settings")
                adb_cmd(adb, serial, "shell", "input", "tap", str(lic_pos[0]), str(lic_pos[1]))
                time.sleep(1.5)
                w_lic = get_layout_windows(android_cli, serial)
                n_lic = assert_app_layout_bounds(w_lic, list(spec["licenses"]), screen_w=1080)

                # Screen 4: PREVIEW @ 360dp (share sample image)
                adb_cmd(
                    adb, serial, "shell", "am", "start",
                    "-n", f"{PACKAGE_NAME}/.MainActivity",
                    "-a", "android.intent.action.SEND",
                    "-d", uri, "-t", "image/png",
                    "--eu", "android.intent.extra.STREAM", uri,
                    "--grant-read-uri-permission",
                )
                time.sleep(3.0)
                w_prev = get_layout_windows(android_cli, serial)
                n_prev = assert_app_layout_bounds(w_prev, list(spec["preview"]), screen_w=1080)

                # Screen 5: CROP @ 360dp (tap Area Shot from Preview)
                area_pos = find_node_center(w_prev, text=str(spec["area_btn"]))
                if area_pos is None:
                    raise RuntimeError(f"[{code}] Area Shot button missing on Preview")
                adb_cmd(adb, serial, "shell", "input", "tap", str(area_pos[0]), str(area_pos[1]))
                time.sleep(2.0)
                w_crop = get_layout_windows(android_cli, serial)
                n_crop = assert_app_layout_bounds(w_crop, list(spec["crop"]), screen_w=1080)
                # Exit Crop cleanly via Back.
                adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
                time.sleep(1.0)

                # Trigger real invalid-image error in MainActivity UI in TR/FR/EN (Finding 9 #4: no `pass` loophole!).
                eres = run_settings_op(adb, serial, f"locerr_{code}", "localized_errors_check", tmp)
                if str(spec["err_exists_needle"]).lower() not in str(eres.get("error_file_exists", "")).lower():
                    raise RuntimeError(f"[{code}] error_file_exists not localized: {eres}")
                if str(spec["err_ocr_needle"]).lower() not in str(eres.get("notice_ocr_failed", "")).lower():
                    raise RuntimeError(f"[{code}] notice_ocr_failed not localized: {eres}")
                ui_err_needle = {
                    "tr": "desteklenen bir görüntü",
                    "fr": "Impossible de lire",
                    "en": "Could not read",
                }[code]
                adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
                adb_cmd(
                    adb, serial, "shell", "am", "start",
                    "-n", f"{PACKAGE_NAME}/.MainActivity",
                    "-a", "android.intent.action.SEND",
                    "-t", "image/png",
                )
                time.sleep(2.0)
                w_loc_err = get_layout_windows(android_cli, serial)
                assert_app_layout_bounds(w_loc_err, [ui_err_needle], screen_w=1080)

                print(
                    f"Locale [{code}] @ 360dp ALL 5 SCREENS + UI ERROR BANNER PASS: "
                    f"nodes(home={n_home}, set={n_set}, lic={n_lic}, prev={n_prev}, crop={n_crop}), ocr={spec['ocr']}"
                )

            # 2 (Finding 11 + Recheck Finding 9 #5): Multi-point grid luminance & text contrast check (light vs dark)!
            def measure_screen_luma(img_path: Path) -> tuple[float, float]:
                im = Image.open(img_path).convert("RGB")
                w_im, h_im = im.size
                bg_samples: list[float] = []
                for gy in range(20):
                    y = int(h_im * (0.14 + 0.72 * gy / 19.0))
                    for gx in range(20):
                        x = int(w_im * (0.06 + 0.88 * gx / 19.0))
                        r, g, b = im.getpixel((x, y))
                        bg_samples.append(0.299 * r + 0.587 * g + 0.114 * b)
                # Inspect top app-bar & header text band for bright foreground pixels.
                max_fg = 0.0
                for y in range(int(h_im * 0.05), int(h_im * 0.24), 4):
                    for x in range(int(w_im * 0.04), int(w_im * 0.90), 4):
                        r, g, b = im.getpixel((x, y))
                        max_fg = max(max_fg, 0.299 * r + 0.587 * g + 0.114 * b)
                return statistics.median(bg_samples), max_fg

            set_dark_mode(adb, serial, android_cli, False)
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
            time.sleep(2.5)
            light_png = tmp / "light_home.png"
            run_cmd([str(android_cli), "--no-metrics", "screen", "capture", "--device", serial, "-o", str(light_png)])
            light_med, _ = measure_screen_luma(light_png)

            set_dark_mode(adb, serial, android_cli, True)
            try:
                adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
                adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
                time.sleep(2.5)
                dark_png = tmp / "dark_home.png"
                run_cmd([str(android_cli), "--no-metrics", "screen", "capture", "--device", serial, "-o", str(dark_png)])
                dark_med, dark_max_fg = measure_screen_luma(dark_png)
                if light_med < 200.0:
                    raise RuntimeError(f"Light mode screen unexpectedly dark! median_luma={light_med:.1f}")
                if dark_med > 65.0:
                    raise RuntimeError(f"Dark mode screen is still bright! median_luma={dark_med:.1f} (light={light_med:.1f})")
                if dark_max_fg < 150.0:
                    raise RuntimeError(f"Dark mode header text lacks legible contrast! max_fg_luma={dark_max_fg:.1f}")
                print(
                    f"Dark mode UI theme PASS (Finding 11 + 9 #5): "
                    f"light_median={light_med:.1f}, dark_median={dark_med:.1f}, dark_fg_max={dark_max_fg:.1f}"
                )
            finally:
                set_dark_mode(adb, serial, android_cli, False)

            # 3. Revoked/broken custom SAF folder -> saves to unsaved/ with SHA-256 preserved, survives restart, recovers cleanly.
            clear_debug_result(adb, serial, "unsaved1")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "-d", uri, "-t", "image/png", "--grant-read-uri-permission",
                "--es", "mode", "settings",
                "--es", "op", "unsaved_test",
                "--es", "run_id", "unsaved1",
            )
            ures = wait_for_debug_result(adb, serial, "unsaved1", tmp)
            if not ures.get("is_unsaved_fallback") or int(ures.get("unsaved_count", 0)) < 1:
                raise RuntimeError(f"Expected unsaved/ fallback, got {ures}")
            saved_sha = ures["unsaved_sha256"]

            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            r_after = run_settings_op(adb, serial, "unsaved_read", "read", tmp)
            if int(r_after.get("unsaved_count", 0)) < 1:
                raise RuntimeError(f"unsaved/ PDF did not survive restart: {r_after}")

            rec = run_settings_op(adb, serial, "unsaved_rec", "recover_unsaved", tmp)
            if int(rec.get("recovered_count", 0)) < 1 or rec.get("remaining_unsaved") != 0:
                raise RuntimeError(f"Recovery failed: {rec}")
            if rec.get("before_sha256") != rec.get("after_sha256") or rec.get("after_sha256") != saved_sha:
                raise RuntimeError(f"SHA-256 mismatch across unsaved/ recovery: {rec} vs {saved_sha}")
            print(f"SAF revoked-folder unsaved/ recovery PASS: recovered '{rec['recovered_name']}' with identical SHA-256")

            # 4. Damaged settings.json falls back cleanly to defaults.
            cres = run_settings_op(adb, serial, "corrupt_cfg", "corrupt_settings", tmp)
            if not cres.get("recovered_from_corruption"):
                raise RuntimeError(f"Corrupted settings fallback failed: {cres}")
            print(f"Damaged settings.json fallback PASS: recovered_from_corruption=True, lang={cres['language']}")
    finally:
        adb_cmd(adb, serial, "shell", "wm", "density", "reset", check=False)
        adb_cmd(adb, serial, "shell", "cmd", "uimode", "night", "no", check=False)

    print("PASS: AT07 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
