"""AT01: Verify shared pandashot-core, desktop cargo tests, Android shell APK, emulator launch, and single-place rebrand."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import tempfile
import time

from android_test_helpers import (
    PACKAGE_NAME,
    assert_app_layout_bounds,
    find_sdk_tools,
    get_layout_windows,
    get_serial,
    run_cmd,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"

FORBIDDEN_PERMISSIONS = {
    "android.permission.INTERNET",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION",
    "android.permission.BIND_ACCESSIBILITY_SERVICE",
    "android.permission.READ_MEDIA_IMAGES",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.READ_EXTERNAL_STORAGE",
}


def check_apk_metadata(aapt2: Path, apk: Path, exp_pkg: str, exp_label: str) -> None:
    """Audit APK permissions, package ID, SDK versions, and label."""
    perms_out = run_cmd([str(aapt2), "dump", "permissions", str(apk)]).stdout
    found_perms = re.findall(r"name='([^']+)'", perms_out)
    bad = [p for p in found_perms if p in FORBIDDEN_PERMISSIONS]
    if bad:
        raise RuntimeError(f"Forbidden permissions in {apk}: {bad}")

    badging = run_cmd([str(aapt2), "dump", "badging", str(apk)]).stdout
    if f"package: name='{exp_pkg}'" not in badging:
        raise RuntimeError(f"Expected package {exp_pkg} in badging:\n{badging[:400]}")
    if "minSdkVersion:'29'" not in badging and "sdkVersion:'29'" not in badging:
        raise RuntimeError(f"Expected minSdk 29 in badging:\n{badging[:400]}")
    if "targetSdkVersion:'35'" not in badging:
        raise RuntimeError(f"Expected targetSdk 35 in badging:\n{badging[:400]}")
    if f"application-label:'{exp_label}'" not in badging:
        raise RuntimeError(f"Expected label '{exp_label}' in badging:\n{badging[:600]}")


def main() -> int:
    """Run AT01 verification."""
    print("=== AT01: Android app shell & shared Rust core ===")
    sdk, adb, aapt2, _, _, android_cli = find_sdk_tools()

    core_res = run_cmd(["cargo", "test"], cwd=REPO_ROOT / "crates" / "pandashot-core")
    if "test result: ok." not in core_res.stdout:
        raise RuntimeError(f"pandashot-core cargo test failed:\n{core_res.stdout}\n{core_res.stderr}")
    print("pandashot-core cargo test PASS")

    tauri_res = run_cmd(["cargo", "test"], cwd=REPO_ROOT / "src-tauri")
    if "36 passed; 0 failed" not in tauri_res.stdout:
        raise RuntimeError(f"src-tauri cargo test did not report 36 passed:\n{tauri_res.stdout}\n{tauri_res.stderr}")
    print("src-tauri desktop cargo test PASS (36/36 passed, 0 failed)")

    run_cmd(["./gradlew", "--no-daemon", "testDebugUnitTest", "assembleDebug"], cwd=ANDROID_DIR, timeout=300)
    if not APK_PATH.is_file():
        raise RuntimeError(f"Built APK not found: {APK_PATH}")
    check_apk_metadata(aapt2, APK_PATH, PACKAGE_NAME, "PandaShot")
    print(f"Android APK build & manifest audit PASS: {PACKAGE_NAME}, minSdk=29, targetSdk=35, 0 forbidden perms")

    serial = get_serial(adb)
    run_cmd([str(adb), "-s", serial, "uninstall", PACKAGE_NAME], check=False)
    run_cmd([str(adb), "-s", serial, "install", "-r", str(APK_PATH)], timeout=120)
    run_cmd([str(adb), "-s", serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity"])
    time.sleep(5.0)
    pid = run_cmd([str(adb), "-s", serial, "shell", "pidof", PACKAGE_NAME], check=False).stdout.strip()
    if not pid:
        raise RuntimeError("PandaShot Android app did not stay alive after 5 seconds")

    windows = get_layout_windows(android_cli, serial)
    checked = assert_app_layout_bounds(windows, ["PandaShot"], screen_w=1080)

    pkg_dump = run_cmd([str(adb), "-s", serial, "shell", "dumpsys", "package", PACKAGE_NAME]).stdout
    in_rt = False
    granted = []
    for line in pkg_dump.splitlines():
        if "runtime permissions:" in line:
            in_rt = True
            continue
        if in_rt:
            if line and not line.startswith("      "):
                in_rt = False
                continue
            if "granted=true" in line:
                granted.append(line.strip())
    if granted:
        raise RuntimeError(f"Unexpected granted runtime permissions: {granted}")
    print(f"Emulator launch & UI layout PASS: pid={pid}, {checked} nodes verified, runtime_perms=0")

    with tempfile.TemporaryDirectory(prefix="pandashot_rebrand_") as td:
        tmp_android = Path(td) / "android"
        shutil.copytree(
            ANDROID_DIR,
            tmp_android,
            ignore=shutil.ignore_patterns("build", ".gradle", "target", "jniLibs", "tessdata"),
        )
        (tmp_android / "local.properties").write_text(f"sdk.dir={sdk}\n", encoding="utf-8")
        (tmp_android / "branding.properties").write_text(
            "appName=RebrandCheck\napplicationId=org.rebrandcheck.android\nfolderName=RebrandCheck\n",
            encoding="utf-8",
        )
        run_cmd(["./gradlew", "--no-daemon", "assembleDebug"], cwd=tmp_android, timeout=300)
        rebrand_apk = tmp_android / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
        check_apk_metadata(aapt2, rebrand_apk, "org.rebrandcheck.android", "RebrandCheck")
        print("Single-place rebrand check PASS: org.rebrandcheck.android / 'RebrandCheck'")

    print("PASS: AT01 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
