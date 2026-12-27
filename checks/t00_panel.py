"""T00(c) automated nonactivating raised-level NSPanel check."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

PANEL_BUNDLE_ID = "org.pandashot.t00-panel-trial"


def get_frontmost_bundle_id() -> str:
    """Return the bundle identifier of the currently frontmost macOS app.

    Returns:
        Bundle identifier string, or empty string if unavailable.
    """
    swift_code = (
        "import AppKit\n"
        "print(NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? \"\")\n"
    )
    proc = subprocess.run(
        ["/usr/bin/swift", "-"],
        input=swift_code,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def find_panel_window_layer(bundle_id: str) -> tuple[int, int] | None:
    """Find an on-screen window owned by bundle_id via Quartz window list.

    Args:
        bundle_id: Target application bundle identifier.

    Returns:
        Tuple of (window_id, layer) if visible on screen, else None.
    """
    swift_code = (
        "import AppKit\n"
        "import CoreGraphics\n"
        "let targetBundle = CommandLine.arguments[1]\n"
        "let info = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) "
        "as? [[String: Any]] ?? []\n"
        "for win in info {\n"
        "  let pid = (win[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value ?? 0\n"
        "  let app = NSRunningApplication(processIdentifier: pid)\n"
        "  if app?.bundleIdentifier == targetBundle {\n"
        "    let num = (win[kCGWindowNumber as String] as? NSNumber)?.intValue ?? 0\n"
        "    let layer = (win[kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0\n"
        "    print(\"\\(num) \\(layer)\")\n"
        "    exit(0)\n"
        "  }\n"
        "}\n"
        "exit(1)\n"
    )
    proc = subprocess.run(
        ["/usr/bin/swift", "-", bundle_id],
        input=swift_code,
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    parts = proc.stdout.strip().split()
    return int(parts[0]), int(parts[1])


def validate_panel_result(
    report: dict[str, object],
    frontmost_before: str,
    frontmost_during: str,
    observed_layer: int | None,
) -> tuple[bool, str]:
    """Validate nonactivating and raised-level properties for the panel trial.

    Args:
        report: JSON payload emitted by PandaShotPanelTrial.app.
        frontmost_before: Frontmost bundle ID before launch.
        frontmost_during: Frontmost bundle ID while the panel is visible.
        observed_layer: kCGWindowLayer reported by CGWindowListCopyWindowInfo.

    Returns:
        Tuple of (is_valid, reason).
    """
    if observed_layer is None:
        return False, "Panel window not observed on screen"
    if observed_layer <= 0:
        return False, f"Panel window layer not raised: {observed_layer}"
    if bool(report.get("app_is_active", True)):
        return False, "Panel app unexpectedly became active"
    if frontmost_during == PANEL_BUNDLE_ID:
        return False, "Panel app stole frontmost focus"
    if frontmost_before and frontmost_during != frontmost_before:
        return (
            False,
            f"Frontmost app changed from {frontmost_before} to {frontmost_during}",
        )
    return (
        True,
        f"layer={observed_layer}, app_is_active=False, "
        f"frontmost stayed '{frontmost_during}'",
    )


def run_negative_self_tests() -> None:
    """Verify validate_panel_result rejects active panels and unraised layers."""
    ok_active, _ = validate_panel_result(
        {"app_is_active": True}, "com.apple.Finder", "com.apple.Finder", 25
    )
    ok_layer, _ = validate_panel_result(
        {"app_is_active": False}, "com.apple.Finder", "com.apple.Finder", 0
    )
    ok_stolen, _ = validate_panel_result(
        {"app_is_active": False}, "com.apple.Finder", PANEL_BUNDLE_ID, 25
    )
    if ok_active or ok_layer or ok_stolen:
        raise RuntimeError(
            "Negative self-test failed: validator accepted invalid panel state."
        )
    print(
        "Negative self-tests PASS: rejected active panel, layer <= 0, "
        "and stolen focus."
    )


def main() -> int:
    """Build and run the automated T00(c) NSPanel check."""
    repo_root = Path(__file__).resolve().parent.parent
    build_script = repo_root / "spike" / "panel-trial" / "build.sh"
    app_path = repo_root / "spike" / "panel-trial" / "build" / "PandaShotPanelTrial.app"

    print("=== T00(c): Floating nonactivating NSPanel trial ===")
    subprocess.run([str(build_script)], check=True)
    run_negative_self_tests()

    frontmost_before = get_frontmost_bundle_id()
    with tempfile.TemporaryDirectory(prefix="pandashot_t00_panel_") as tmp_name:
        out_json = Path(tmp_name) / "panel_report.json"
        proc = subprocess.Popen(
            [
                "/usr/bin/open",
                "-n",
                "-W",
                str(app_path),
                "--args",
                "--auto-check-out",
                str(out_json),
            ]
        )

        observed: tuple[int, int] | None = None
        frontmost_during = ""
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline:
            observed = find_panel_window_layer(PANEL_BUNDLE_ID)
            if observed is not None:
                frontmost_during = get_frontmost_bundle_id()
                break
            time.sleep(0.1)

        proc.wait(timeout=10)
        if not out_json.is_file():
            print("FAIL: Panel trial wrote no JSON report.", file=sys.stderr)
            return 1
        report = json.loads(out_json.read_text(encoding="utf-8"))

    observed_layer = observed[1] if observed is not None else None
    ok, msg = validate_panel_result(
        report, frontmost_before, frontmost_during, observed_layer
    )
    if not ok:
        print(f"FAIL: {msg} (report={report})", file=sys.stderr)
        return 1

    print(f"Automated panel check PASS: {msg} (report={report})")
    print(
        "WAITING (OWNER): Run ./spike/panel-trial/run.sh, enter a full-screen app, "
        "confirm the panel is visible and typing continues there."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
