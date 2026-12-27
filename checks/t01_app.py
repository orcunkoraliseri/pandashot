"""T01 verification: universal system-bar Tauri app with no Dock icon or window."""

from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_TAURI = REPO_ROOT / "src-tauri"
DEFAULT_APP = (
    SRC_TAURI
    / "target"
    / "universal-apple-darwin"
    / "release"
    / "bundle"
    / "macos"
    / "PandaShot.app"
)
SIGN_IDENTITY = os.environ.get("PANDASHOT_SIGN_IDENTITY", "pdfShot Local Dev")


def get_app_path() -> Path:
    """Return target app path from PANDASHOT_APP env var or repo build output.

    Returns:
        Path to the `.app` bundle.
    """
    override = os.environ.get("PANDASHOT_APP", "").strip()
    return Path(override) if override else DEFAULT_APP


def check_info_plist(
    plist_data: dict[str, object], expected_name: str, expected_id: str
) -> tuple[bool, str]:
    """Validate required Info.plist keys for T01.

    Args:
        plist_data: Parsed Info.plist dictionary.
        expected_name: Expected CFBundleName / product name.
        expected_id: Expected CFBundleIdentifier.

    Returns:
        Tuple of (is_valid, reason).
    """
    if plist_data.get("LSMinimumSystemVersion") != "13.0":
        return False, f"LSMinimumSystemVersion={plist_data.get('LSMinimumSystemVersion')}"
    if plist_data.get("LSUIElement") is not True:
        return False, f"LSUIElement={plist_data.get('LSUIElement')}"
    if plist_data.get("CFBundleIdentifier") != expected_id:
        return False, f"CFBundleIdentifier={plist_data.get('CFBundleIdentifier')}"
    if plist_data.get("CFBundleName") != expected_name:
        return False, f"CFBundleName={plist_data.get('CFBundleName')}"
    return True, "Info.plist OK"


def check_window_layers(layers: list[int]) -> tuple[bool, str]:
    """Verify at least one status-bar item (layer 25) and zero normal windows.

    Args:
        layers: Window layers observed for the running app PID.

    Returns:
        Tuple of (is_valid, reason).
    """
    has_tray = 25 in layers
    normal_windows = [ly for ly in layers if ly == 0]
    if not has_tray:
        return False, f"No status bar item (layer 25) found in {layers}"
    if normal_windows:
        return False, f"Unexpected normal window (layer 0) found in {layers}"
    return True, f"tray layer 25 present, 0 normal windows (layers={layers})"


def inspect_pid_windows(pid: int) -> list[int]:
    """Query Quartz for all window layers owned by pid (including status items).

    Args:
        pid: Process identifier.

    Returns:
        List of kCGWindowLayer values for windows owned by pid.
    """
    swift_code = (
        "import CoreGraphics\n"
        "import Foundation\n"
        "let targetPid = Int32(CommandLine.arguments[1]) ?? -1\n"
        "let info = CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) "
        "as? [[String: Any]] ?? []\n"
        "var layers: [Int] = []\n"
        "for win in info {\n"
        "  let owner = (win[kCGWindowOwnerPID as String] as? NSNumber)"
        "?.int32Value ?? 0\n"
        "  if owner == targetPid {\n"
        "    let layer = (win[kCGWindowLayer as String] as? NSNumber)?.intValue ?? -1\n"
        "    let alpha = (win[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 0\n"
        "    let onscreen = (win[kCGWindowIsOnscreen as String] as? NSNumber)"
        "?.boolValue ?? (layer == 25 && alpha > 0)\n"
        "    if onscreen {\n"
        "      layers.append(layer)\n"
        "    }\n"
        "  }\n"
        "}\n"
        "print(layers.map(String.init).joined(separator: \",\"))\n"
    )
    proc = subprocess.run(
        ["/usr/bin/swift", "-", str(pid)],
        input=swift_code,
        check=True,
        capture_output=True,
        text=True,
    )
    raw = proc.stdout.strip()
    if not raw:
        return []
    return [int(x) for x in raw.split(",") if x]


def get_minos(bin_path: Path, arch: str) -> str:
    """Return LC_BUILD_VERSION minos for a Mach-O slice.

    Args:
        bin_path: Path to executable binary.
        arch: Architecture name (arm64 or x86_64).

    Returns:
        Minimum macOS version string.
    """
    proc = subprocess.run(
        ["/usr/bin/otool", "-arch", arch, "-l", str(bin_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    in_build = False
    for line in proc.stdout.splitlines():
        if "LC_BUILD_VERSION" in line:
            in_build = True
        elif in_build and line.strip().startswith("minos "):
            return line.strip().split()[1]
    return ""


def verify_app_bundle(app_path: Path, expected_name: str, expected_id: str) -> None:
    """Verify signature, architectures, minos, and Info.plist of an .app bundle.

    Args:
        app_path: Path to `.app` bundle.
        expected_name: Expected product name.
        expected_id: Expected bundle identifier.
    """
    if not app_path.is_dir():
        raise RuntimeError(f"App bundle missing: {app_path}")
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app_path)],
        check=True,
    )
    req_proc = subprocess.run(
        ["/usr/bin/codesign", "-d", "-r-", str(app_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    req_text = req_proc.stdout + req_proc.stderr
    if "cdhash" in req_text.lower():
        raise RuntimeError(f"App appears ad-hoc signed: {req_text.strip()}")
    if f'identifier "{expected_id}"' not in req_text:
        raise RuntimeError(
            f"Signing identifier mismatch (expected {expected_id}): {req_text.strip()}"
        )

    plist_path = app_path / "Contents" / "Info.plist"
    with plist_path.open("rb") as handle:
        plist_data = plistlib.load(handle)
    ok_plist, plist_msg = check_info_plist(plist_data, expected_name, expected_id)
    if not ok_plist:
        raise RuntimeError(f"Info.plist check failed: {plist_msg}")

    exec_name = str(plist_data["CFBundleExecutable"])
    bin_path = app_path / "Contents" / "MacOS" / exec_name
    archs = subprocess.check_output(
        ["/usr/bin/lipo", "-archs", str(bin_path)], text=True
    ).strip()
    if "arm64" not in archs.split() or "x86_64" not in archs.split():
        raise RuntimeError(f"Binary not universal ({archs}): {bin_path}")
    for arch in ("arm64", "x86_64"):
        minos = get_minos(bin_path, arch)
        if minos != "13.0":
            raise RuntimeError(f"{arch} minos expected 13.0, got '{minos}'")


def find_pid_for_executable(exec_path: Path) -> int:
    """Return PID running exec_path or 0 if not found.

    Args:
        exec_path: Full path to the app's main executable.

    Returns:
        PID integer or 0.
    """
    proc = subprocess.run(
        ["/usr/bin/pgrep", "-f", str(exec_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    for line in proc.stdout.splitlines():
        if line.strip().isdigit():
            return int(line.strip())
    return 0


def run_negative_self_tests() -> None:
    """Prove T01 checks reject missing LSUIElement and open normal windows."""
    ok_ui, _ = check_info_plist(
        {
            "LSMinimumSystemVersion": "13.0",
            "LSUIElement": False,
            "CFBundleIdentifier": "org.pandashot.app",
            "CFBundleName": "PandaShot",
        },
        "PandaShot",
        "org.pandashot.app",
    )
    ok_win, _ = check_window_layers([25, 0])
    ok_notray, _ = check_window_layers([])
    if ok_ui or ok_win or ok_notray:
        raise RuntimeError("Negative self-test accepted invalid T01 state.")
    print(
        "Negative self-tests PASS: rejected LSUIElement=false, "
        "open layer-0 window, and missing tray item."
    )


def run_rebrand_test() -> None:
    """Copy project to temp dir, change name & ID in tauri.conf.json, and build."""
    new_name = "PandaShotRebrandTest"
    new_id = "org.pandashot.rebrand-test"
    with tempfile.TemporaryDirectory(prefix="pandashot_t01_rebrand_") as tmp_name:
        tmp_root = Path(tmp_name) / "proj"
        shutil.copytree(
            REPO_ROOT,
            tmp_root,
            ignore=shutil.ignore_patterns(
                ".git",
                "target",
                "node_modules",
                "spike",
                "PandaShot_private_samples",
                "pdfShot_private_samples",
                "dist",
                "dist-release",
                ".claude",
                ".cadence",
                "checks",
                "Prompts",
            ),
        )
        os.symlink(REPO_ROOT / "node_modules", tmp_root / "node_modules")
        conf_path = tmp_root / "src-tauri" / "tauri.conf.json"
        conf = json.loads(conf_path.read_text(encoding="utf-8"))
        conf["productName"] = new_name
        conf["identifier"] = new_id
        conf_path.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")

        subprocess.run([str(tmp_root / "src-tauri" / "build-signed.sh")], check=True)
        rebuilt = (
            tmp_root
            / "src-tauri"
            / "target"
            / "universal-apple-darwin"
            / "release"
            / "bundle"
            / "macos"
            / f"{new_name}.app"
        )
        verify_app_bundle(rebuilt, new_name, new_id)
        print(f"Rebrand test PASS: built & verified {rebuilt.name} ({new_id})")


def main() -> int:
    """Run all T01 verification checks."""
    print("=== T01: System bar app check ===")
    run_negative_self_tests()

    app_override = os.environ.get("PANDASHOT_APP", "").strip()
    if not app_override:
        subprocess.run(["npm", "run", "build:web"], cwd=REPO_ROOT, check=True)
        subprocess.run(["cargo", "test"], cwd=SRC_TAURI, check=True)
        subprocess.run(
            ["cargo", "check", "--target", "x86_64-apple-darwin"],
            cwd=SRC_TAURI,
            check=True,
        )
        subprocess.run([str(SRC_TAURI / "build-signed.sh")], check=True)

    app_path = get_app_path()
    conf = json.loads((SRC_TAURI / "tauri.conf.json").read_text(encoding="utf-8"))
    expected_name = str(conf["productName"])
    expected_id = str(conf["identifier"])
    verify_app_bundle(app_path, expected_name, expected_id)
    print(f"Bundle check PASS: {app_path} (universal, minos=13.0, signed, LSUIElement)")

    plist_path = app_path / "Contents" / "Info.plist"
    with plist_path.open("rb") as handle:
        exec_name = str(plistlib.load(handle)["CFBundleExecutable"])
    exec_path = app_path / "Contents" / "MacOS" / exec_name

    # Launch via open -n, verify alive >= 5 s, tray item present, 0 normal windows.
    subprocess.run(["/usr/bin/open", "-n", str(app_path)], check=True)
    pid = 0
    for _ in range(30):
        pid = find_pid_for_executable(exec_path)
        if pid > 0:
            break
        time.sleep(0.2)
    if pid <= 0:
        raise RuntimeError("Launched app PID not found.")
    try:
        time.sleep(5.0)
        try:
            os.kill(pid, 0)
        except ProcessLookupError as exc:
            raise RuntimeError("App exited before 5 seconds.") from exc
        layers = inspect_pid_windows(pid)
        ok_win, win_msg = check_window_layers(layers)
        if not ok_win:
            raise RuntimeError(win_msg)
        print(f"Running app check PASS (pid={pid}, lived >= 5s): {win_msg}")
    finally:
        if pid > 0:
            try:
                os.kill(pid, 15)
            except ProcessLookupError:
                pass
            for _ in range(30):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.1)
    try:
        os.kill(pid, 0)
        raise RuntimeError(f"App PID {pid} did not quit cleanly.")
    except ProcessLookupError:
        print("Clean quit PASS.")

    if not app_override:
        run_rebrand_test()

    print("PASS: T01 automated checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
