"""T00(b) ScreenCaptureKit capture, exclusion, and rebuild permission check."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from PIL import Image

SIGN_IDENTITY = os.environ.get("PANDASHOT_SIGN_IDENTITY", "pdfShot Local Dev")
BUNDLE_ID = "org.pandashot.t00-capture-trial"

# Marker centers in 2x pixel coordinates (matching PatternWindow logical points).
MARKER_A_CENTER = (140, 180)
MARKER_A_RGB = (18, 173, 229)
MARKER_B_CENTER = (240, 180)
MARKER_B_RGB = (229, 77, 18)


def sha256_file(path: Path) -> str:
    """Compute the SHA-256 hex digest of a file.

    Args:
        path: File path to hash.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def identity_exists(identity: str) -> bool:
    """Return True if the named code-signing identity is valid in Keychain.

    Args:
        identity: Common name of the signing certificate.

    Returns:
        True when present in security find-identity output.
    """
    proc = subprocess.run(
        ["/usr/bin/security", "find-identity", "-v", "-p", "codesigning"],
        check=False,
        capture_output=True,
        text=True,
    )
    return f'"{identity}"' in proc.stdout


def load_rgb_and_icc(path: Path) -> tuple[Image.Image, bytes]:
    """Load an image as RGB alongside its raw embedded ICC profile bytes.

    Args:
        path: Path to the PNG image.

    Returns:
        Tuple of (RGB Image, raw ICC bytes).
    """
    with Image.open(path) as img:
        icc = img.info.get("icc_profile", b"")
        rgb = img.convert("RGB")
        return rgb, icc


def compare_images_exact(
    ref_img: Image.Image,
    ref_icc: bytes,
    cand_img: Image.Image,
    cand_icc: bytes,
) -> tuple[bool, str]:
    """Compare raw RGB pixels and raw ICC bytes separately for exact equality.

    Args:
        ref_img: Reference RGB image.
        ref_icc: Reference raw ICC profile bytes.
        cand_img: Candidate RGB image.
        cand_icc: Candidate raw ICC profile bytes.

    Returns:
        Tuple of (is_equal, diagnostic_summary).
    """
    if ref_img.size != cand_img.size:
        return False, f"size mismatch: ref={ref_img.size}, cand={cand_img.size}"

    ref_bytes = ref_img.tobytes()
    cand_bytes = cand_img.tobytes()
    diff_pixels = 0
    max_diff = 0
    first_diff: str | None = None

    if ref_bytes != cand_bytes:
        width = ref_img.width
        for idx in range(0, len(ref_bytes), 3):
            r0, g0, b0 = ref_bytes[idx], ref_bytes[idx + 1], ref_bytes[idx + 2]
            r1, g1, b1 = cand_bytes[idx], cand_bytes[idx + 1], cand_bytes[idx + 2]
            if (r0, g0, b0) != (r1, g1, b1):
                diff_pixels += 1
                step = max(abs(r0 - r1), abs(g0 - g1), abs(b0 - b1))
                if step > max_diff:
                    max_diff = step
                if first_diff is None:
                    px_idx = idx // 3
                    y_pos, x_pos = divmod(px_idx, width)
                    first_diff = (
                        f"({x_pos},{y_pos}) ref={(r0, g0, b0)} cand={(r1, g1, b1)}"
                    )

    icc_equal = ref_icc == cand_icc
    if diff_pixels == 0 and icc_equal:
        return True, f"0 pixel diffs, ICC equal ({len(ref_icc)} bytes)"

    details = (
        f"diff_pixels={diff_pixels}, max_diff={max_diff}, "
        f"first_diff={first_diff}, icc_equal={icc_equal} "
        f"(ref={len(ref_icc)}B, cand={len(cand_icc)}B)"
    )
    return False, details


def pixel_close(
    actual: tuple[int, int, int], expected: tuple[int, int, int], tol: int = 8
) -> bool:
    """Return True if an RGB triple is within tol per channel of expected.

    Args:
        actual: Sampled RGB pixel.
        expected: Target marker RGB color.
        tol: Allowed per-channel tolerance for color-managed marker detection.

    Returns:
        True when all channels are within tol.
    """
    return all(abs(a - e) <= tol for a, e in zip(actual, expected))


def check_window_listed(window_id: int, bundle_id: str) -> bool:
    """Verify via Quartz CGWindowListCopyWindowInfo that a window is on screen.

    Args:
        window_id: macOS CGWindowID / NSWindow.windowNumber.
        bundle_id: Owning application bundle identifier.

    Returns:
        True when the window is present in the on-screen window list.
    """
    swift_code = (
        "import AppKit\n"
        "import CoreGraphics\n"
        "let targetId = Int(CommandLine.arguments[1]) ?? -1\n"
        "let targetBundle = CommandLine.arguments[2]\n"
        "let opts: CGWindowListOption = [.optionOnScreenOnly]\n"
        "let info = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) "
        "as? [[String: Any]] ?? []\n"
        "for win in info {\n"
        "  let num = (win[kCGWindowNumber as String] as? NSNumber)?.intValue ?? -1\n"
        "  if num == targetId {\n"
        "    let pid = (win[kCGWindowOwnerPID as String] as? NSNumber)"
        "?.int32Value ?? 0\n"
        "    let app = NSRunningApplication(processIdentifier: pid)\n"
        "    if app?.bundleIdentifier == targetBundle {\n"
        "      print(\"FOUND\")\n"
        "      exit(0)\n"
        "    }\n"
        "  }\n"
        "}\n"
        "exit(1)\n"
    )
    proc = subprocess.run(
        ["/usr/bin/swift", "-", str(window_id), bundle_id],
        input=swift_code,
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0 and "FOUND" in proc.stdout


def wait_for_file(path: Path, timeout: float = 12.0) -> bool:
    """Poll until a file exists and is non-empty or timeout expires.

    Args:
        path: File path to wait for.
        timeout: Maximum wait time in seconds.

    Returns:
        True if the file appeared with content before timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            return True
        time.sleep(0.05)
    return False


def main() -> int:
    """Run T00(b) capture, exclusion, negative self-test, and rebuild checks."""
    repo_root = Path(__file__).resolve().parent.parent
    pattern_build = repo_root / "spike" / "pattern-window" / "build.sh"
    pattern_bin = repo_root / "spike" / "pattern-window" / "build" / "pattern-window"
    capture_build = repo_root / "spike" / "capture-trial" / "build.sh"
    capture_app = (
        repo_root / "spike" / "capture-trial" / "build" / "PandaShotCaptureTrial.app"
    )
    capture_bin = capture_app / "Contents" / "MacOS" / "PandaShotCaptureTrial"

    print("=== T00(b): ScreenCaptureKit exact capture and exclusion trial ===")
    if not identity_exists(SIGN_IDENTITY):
        print(
            f"WAITING: Signing identity '{SIGN_IDENTITY}' not found. "
            "OWNER must run ./scripts/make-dev-cert.sh first."
        )
        return 2

    subprocess.run([str(pattern_build)], check=True)
    subprocess.run([str(capture_build)], check=True)

    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(capture_app)],
        check=True,
    )
    req_proc = subprocess.run(
        ["/usr/bin/codesign", "-d", "-r-", str(capture_app)],
        check=True,
        capture_output=True,
        text=True,
    )
    req_text = req_proc.stdout + req_proc.stderr
    if "cdhash" in req_text.lower():
        print(
            f"FAIL: App appears ad-hoc signed (cdhash requirement): {req_text.strip()}",
            file=sys.stderr,
        )
        return 1
    print(f"Code signature verified: {req_text.strip()}")

    with tempfile.TemporaryDirectory(prefix="pandashot_t00_capture_") as tmp_name:
        tmp = Path(tmp_name)
        ready_file = tmp / "pattern_ready.json"
        pattern_proc = subprocess.Popen(
            [str(pattern_bin), "--ready-file", str(ready_file)]
        )
        try:
            if not wait_for_file(ready_file, timeout=10.0):
                print("FAIL: PatternWindow did not become ready.", file=sys.stderr)
                return 1
            ready_info = json.loads(ready_file.read_text(encoding="utf-8"))
            scale = float(ready_info.get("scale", 2.0))
            marker_a = (int(70 * scale), int(90 * scale))
            marker_b = (int(120 * scale), int(90 * scale))

            ref1_path = tmp / "ref1.png"
            ref2_path = tmp / "ref2.png"
            sc1 = subprocess.run(
                ["/usr/sbin/screencapture", "-x", str(ref1_path)],
                check=False,
                capture_output=True,
                text=True,
            )
            sc2 = subprocess.run(
                ["/usr/sbin/screencapture", "-x", str(ref2_path)],
                check=False,
                capture_output=True,
                text=True,
            )
            if sc1.returncode != 0 or sc2.returncode != 0 or not ref1_path.is_file():
                print(
                    "WAITING: screencapture -x failed. OWNER must grant Screen "
                    "Recording permission to the tool running checks."
                )
                return 2

            ref1_img, ref1_icc = load_rgb_and_icc(ref1_path)
            ref2_img, ref2_icc = load_rgb_and_icc(ref2_path)

            pix_a = ref1_img.getpixel(marker_a)
            pix_b = ref1_img.getpixel(marker_b)
            if not (
                pixel_close(pix_a, MARKER_A_RGB) and pixel_close(pix_b, MARKER_B_RGB)
            ):
                print(
                    "WAITING: Pattern markers not visible in screencapture reference "
                    f"(A={pix_a} expected ~{MARKER_A_RGB}, "
                    f"B={pix_b} expected ~{MARKER_B_RGB}). "
                    "OWNER must grant Screen Recording permission to the tool "
                    "running checks (or ensure the display is unlocked)."
                )
                return 2

            refs_ok, refs_msg = compare_images_exact(
                ref1_img, ref1_icc, ref2_img, ref2_icc
            )
            if not refs_ok:
                print(
                    f"FAIL: Two screencapture references differed: {refs_msg}",
                    file=sys.stderr,
                )
                return 1
            print(f"Reference stability PASS: {refs_msg}")

            # Capture with trial app's own visible magenta window on top.
            cap1_path = tmp / "capture1.png"
            status1_path = tmp / "status1.json"
            win_ready_path = tmp / "win_ready.json"
            proceed_path = tmp / "proceed.flag"
            with_win_ref = tmp / "with_window_ref.png"

            open_proc = subprocess.Popen(
                [
                    "/usr/bin/open",
                    "-n",
                    "-W",
                    str(capture_app),
                    "--args",
                    "--show-window",
                    "--window-ready",
                    str(win_ready_path),
                    "--proceed-file",
                    str(proceed_path),
                    "--out",
                    str(cap1_path),
                    "--status",
                    str(status1_path),
                ]
            )
            if not wait_for_file(win_ready_path, timeout=10.0):
                open_proc.terminate()
                print("FAIL: Trial app window did not become ready.", file=sys.stderr)
                return 1

            win_info = json.loads(win_ready_path.read_text(encoding="utf-8"))
            win_id = int(win_info["window_id"])
            if not check_window_listed(win_id, BUNDLE_ID):
                proceed_path.write_text("go\n", encoding="utf-8")
                open_proc.wait(timeout=15)
                print(
                    f"FAIL: Trial window {win_id} not found in on-screen window list.",
                    file=sys.stderr,
                )
                return 1

            subprocess.run(
                ["/usr/sbin/screencapture", "-x", str(with_win_ref)],
                check=True,
            )
            ww_img, ww_icc = load_rgb_and_icc(with_win_ref)
            center_px = ww_img.getpixel((ww_img.width // 2, ww_img.height // 2))
            if not (center_px[0] > 200 and center_px[1] < 60 and center_px[2] > 200):
                proceed_path.write_text("go\n", encoding="utf-8")
                open_proc.wait(timeout=15)
                print(
                    "FAIL: Magenta trial window not visible in reference screenshot "
                    f"(center pixel {center_px}).",
                    file=sys.stderr,
                )
                return 1
            print(
                f"Trial window visibility confirmed (id={win_id}, center={center_px})."
            )

            proceed_path.write_text("go\n", encoding="utf-8")
            open_proc.wait(timeout=20)

            if not status1_path.is_file():
                print("FAIL: Trial app wrote no status1.json.", file=sys.stderr)
                return 1
            status1 = json.loads(status1_path.read_text(encoding="utf-8"))
            if status1.get("permission_denied"):
                print(
                    "WAITING: Screen Recording permission denied for "
                    f"{capture_app}. OWNER must grant it in System Settings -> "
                    "Privacy & Security -> Screen Recording."
                )
                return 2
            if not status1.get("ok"):
                print(f"FAIL: Trial capture failed: {status1}", file=sys.stderr)
                return 1

            cap1_img, cap1_icc = load_rgb_and_icc(cap1_path)
            cap1_ok, cap1_msg = compare_images_exact(
                ref1_img, ref1_icc, cap1_img, cap1_icc
            )
            if not cap1_ok:
                print(
                    f"FAIL: Pattern test mismatch (STOP and ask owner): {cap1_msg} "
                    f"status={status1}",
                    file=sys.stderr,
                )
                return 1
            print(f"Pattern test + exclusion PASS: {cap1_msg}")
            print(f"Capture metadata: {json.dumps(status1, sort_keys=True)}")

            # Negative comparator self-tests.
            mutated = bytearray(ref1_img.tobytes())
            mutated[0] = (mutated[0] + 1) % 256
            mut_img = Image.frombytes("RGB", ref1_img.size, bytes(mutated))
            neg_px_ok, _ = compare_images_exact(ref1_img, ref1_icc, mut_img, ref1_icc)
            if neg_px_ok:
                print("FAIL: Negative self-test accepted 1-step pixel change.")
                return 1

            bad_icc = bytes([ref1_icc[0] ^ 1]) + ref1_icc[1:] if ref1_icc else b"x"
            neg_icc_ok, _ = compare_images_exact(ref1_img, ref1_icc, ref1_img, bad_icc)
            if neg_icc_ok:
                print("FAIL: Negative self-test accepted 1-byte ICC change.")
                return 1

            neg_ww_ok, _ = compare_images_exact(ref1_img, ref1_icc, ww_img, ww_icc)
            if neg_ww_ok:
                print(
                    "FAIL: Negative self-test accepted reference with visible window."
                )
                return 1
            print(
                "Negative self-tests PASS: rejected 1-step pixel diff, "
                "1-byte ICC diff, and visible-window image."
            )

            # Rebuild and verify Screen Recording permission survives rebuild.
            hash_before = sha256_file(capture_bin)
            subprocess.run([str(capture_build)], check=True)
            hash_after = sha256_file(capture_bin)
            if hash_before == hash_after:
                print("FAIL: Binary hash did not change on rebuild.", file=sys.stderr)
                return 1
            print(f"Rebuild hash changed: {hash_before[:12]} -> {hash_after[:12]}")

            cap2_path = tmp / "capture2.png"
            status2_path = tmp / "status2.json"
            subprocess.run(
                [
                    "/usr/bin/open",
                    "-n",
                    "-W",
                    str(capture_app),
                    "--args",
                    "--out",
                    str(cap2_path),
                    "--status",
                    str(status2_path),
                ],
                check=False,
                timeout=15,
            )
            if not status2_path.is_file():
                print("FAIL: Rebuilt app wrote no status2.json.", file=sys.stderr)
                return 1
            status2 = json.loads(status2_path.read_text(encoding="utf-8"))
            if status2.get("permission_denied") or not status2.get("ok"):
                print(
                    f"FAIL: Rebuilt app failed to capture without prompt: {status2}",
                    file=sys.stderr,
                )
                return 1
            cap2_img, cap2_icc = load_rgb_and_icc(cap2_path)
            cap2_ok, cap2_msg = compare_images_exact(
                ref1_img, ref1_icc, cap2_img, cap2_icc
            )
            if not cap2_ok:
                print(f"FAIL: Rebuilt capture mismatch: {cap2_msg}", file=sys.stderr)
                return 1
            print(f"Rebuild permission persistence PASS: {cap2_msg}")
            print("PASS: T00(b) capture, exclusion, and signing persistence verified.")
            return 0
        finally:
            pattern_proc.terminate()
            try:
                pattern_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pattern_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
