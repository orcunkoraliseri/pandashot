"""T04 verification: Screen Shot exact capture, exclusion, title, folder fallback."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import pikepdf
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_APP = (
    REPO_ROOT
    / "src-tauri"
    / "target"
    / "universal-apple-darwin"
    / "release"
    / "bundle"
    / "macos"
    / "PandaShot.app"
)
PATTERN_BUILD = REPO_ROOT / "spike" / "pattern-window" / "build.sh"
PATTERN_BIN = REPO_ROOT / "spike" / "pattern-window" / "build" / "pattern-window"
BUNDLE_ID = "org.pandashot.desktop"
MARKER_A_RGB = (18, 173, 229)
MARKER_B_RGB = (229, 77, 18)
LOG_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})")


def get_app_path() -> Path:
    """Return target PandaShot.app path.

    Returns:
        Path to `.app` bundle.
    """
    override = os.environ.get("PANDASHOT_APP", "").strip()
    return Path(override) if override else DEFAULT_APP


def wait_for_file(path: Path, timeout: float = 15.0) -> bool:
    """Wait until path exists and is non-empty or timeout expires.

    Args:
        path: File path.
        timeout: Maximum seconds to wait.

    Returns:
        True when file appeared with content.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            return True
        time.sleep(0.05)
    return False


def load_rgb_and_icc(path: Path) -> tuple[Image.Image, bytes]:
    """Load PNG image as RGB plus raw ICC bytes.

    Args:
        path: PNG path.

    Returns:
        Tuple of (RGB Image, ICC bytes).
    """
    with Image.open(path) as img:
        return img.convert("RGB"), img.info.get("icc_profile", b"")


def pixel_close(
    actual: tuple[int, int, int], expected: tuple[int, int, int], tol: int = 8
) -> bool:
    """Check marker RGB values within tolerance.

    Args:
        actual: Observed pixel.
        expected: Target marker pixel.
        tol: Per-channel tolerance.

    Returns:
        True when close.
    """
    return all(abs(a - e) <= tol for a, e in zip(actual, expected))


def compare_pdf_to_ref(
    pdf_path: Path, ref_img: Image.Image, ref_icc: bytes, scale: float
) -> tuple[bool, str]:
    """Verify PDF raw image stream, ICC bytes, MediaBox, and syntax vs reference.

    Args:
        pdf_path: Output PDF path.
        ref_img: Reference RGB image.
        ref_icc: Reference ICC profile bytes.
        scale: Backing scale factor.

    Returns:
        Tuple of (is_equal, diagnostic).
    """
    with pikepdf.open(pdf_path) as pdf:
        problems = pdf.check()
        if problems:
            return False, f"pikepdf problems: {problems}"
        if len(pdf.pages) != 1:
            return False, f"Expected 1 page, got {len(pdf.pages)}"
        page = pdf.pages[0]
        mb = [float(v) for v in page.MediaBox]
        exp_w = ref_img.width / scale
        exp_h = ref_img.height / scale
        if abs((mb[2] - mb[0]) - exp_w) > 0.01 or abs((mb[3] - mb[1]) - exp_h) > 0.01:
            return False, f"MediaBox mismatch: got={mb}, exp=[0,0,{exp_w},{exp_h}]"
        im = page.Resources.XObject["/Im0"]
        if im.get("/Filter") != pikepdf.Name("/FlateDecode"):
            return False, f"Unexpected filter: {im.get('/Filter')}"
        if "/Decode" in im:
            return False, "Unexpected /Decode"
        cs = im.get("/ColorSpace")
        if not (isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased")):
            return False, f"Unlinked ColorSpace: {cs}"
        pdf_icc = bytes(cs[1].read_bytes())
        if pdf_icc != ref_icc:
            return False, f"ICC mismatch: pdf={len(pdf_icc)}B ref={len(ref_icc)}B"
        raw_px = bytes(im.read_bytes())
        ref_px = ref_img.tobytes()
        if raw_px != ref_px:
            diff_pixels = 0
            max_diff = 0
            first_diff = None
            for idx in range(0, min(len(raw_px), len(ref_px)), 3):
                if raw_px[idx : idx + 3] != ref_px[idx : idx + 3]:
                    diff_pixels += 1
                    step = max(
                        abs(raw_px[idx] - ref_px[idx]),
                        abs(raw_px[idx + 1] - ref_px[idx + 1]),
                        abs(raw_px[idx + 2] - ref_px[idx + 2]),
                    )
                    max_diff = max(max_diff, step)
                    if first_diff is None:
                        y_p, x_p = divmod(idx // 3, ref_img.width)
                        first_diff = (x_p, y_p, raw_px[idx : idx + 3], ref_px[idx : idx + 3])
            return (
                False,
                f"diff_pixels={diff_pixels}, max_diff={max_diff}, first={first_diff}",
            )
    return True, f"0 pixel diffs, ICC equal ({len(ref_icc)}B), {exp_w}x{exp_h}pt"


def check_no_screencapture_calls() -> None:
    """Confirm app source files never call /usr/sbin/screencapture."""
    hits: list[str] = []
    for root in (REPO_ROOT / "src", REPO_ROOT / "src-tauri"):
        for item in root.rglob("*"):
            if not item.is_file() or "target" in item.parts or "binaries" in item.parts:
                continue
            if item.suffix not in (".rs", ".swift", ".m", ".h", ".js", ".ts", ".sh", ".html", ".json"):
                continue
            text = item.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), 1):
                if re.search(r"\bscreencapture\b", line, re.IGNORECASE):
                    hits.append(f"{item}:{lineno}: {line.strip()}")
    if hits:
        raise RuntimeError(f"App code references screencapture:\n" + "\n".join(hits))
    print("No-screencapture audit PASS: 0 references in src/ and src-tauri/.")


def check_window_listed(window_id: int, bundle_id: str) -> bool:
    """Verify window_id appears in Quartz on-screen window list for bundle_id."""
    swift_code = (
        "import AppKit\n"
        "import CoreGraphics\n"
        "let targetId = Int(CommandLine.arguments[1]) ?? -1\n"
        "let targetBundle = CommandLine.arguments[2]\n"
        "let info = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) "
        "as? [[String: Any]] ?? []\n"
        "for win in info {\n"
        "  let num = (win[kCGWindowNumber as String] as? NSNumber)?.intValue ?? -1\n"
        "  if num == targetId {\n"
        "    let pid = (win[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value ?? 0\n"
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


def audit_stop_timeout(status: dict[str, object], label: str) -> None:
    """If a capture hit stop_timed_out, verify helper gone and replayd stopped <= 2 s."""
    if not status.get("stop_timed_out"):
        return
    pid = int(status.get("helper_pid", 0))
    if pid > 0:
        try:
            os.kill(pid, 0)
            raise RuntimeError(f"[{label}] Helper PID {pid} still alive after timeout!")
        except ProcessLookupError:
            pass
    exit_local = str(status.get("helper_exit_local", ""))
    exit_dt = datetime.strptime(exit_local, "%Y-%m-%d %H:%M:%S.%f")
    out = subprocess.check_output(
        [
            "/usr/bin/log",
            "show",
            "--start",
            (exit_dt - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S"),
            "--end",
            (exit_dt + timedelta(seconds=4)).strftime("%Y-%m-%d %H:%M:%S"),
            "--style",
            "compact",
            "--predicate",
            'process == "replayd"',
        ],
        text=True,
    )
    for line in out.splitlines():
        if "applicationDisconnected" in line or "stopAllStreamsWithError" in line:
            m = LOG_TS_RE.match(line)
            if m:
                ldt = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f")
                delta = (ldt - exit_dt).total_seconds()
                if -0.5 <= delta <= 2.0:
                    print(
                        f"  [{label}] Audited STOP_TIMEOUT (pid={pid}, "
                        f"stop_ms={status.get('stop_ms')}, replayd_delta={delta:.3f}s)"
                    )
                    return
    raise RuntimeError(
        f"[{label}] STOP_TIMEOUT failed replayd <= 2s check (pid={pid}, exit={exit_local})"
    )


def take_ref(path: Path, scale: float) -> tuple[Image.Image, bytes]:
    """Capture screencapture reference and verify pattern markers."""
    subprocess.run(["/usr/sbin/screencapture", "-x", str(path)], check=True)
    img, icc = load_rgb_and_icc(path)
    ma = (int(70 * scale), int(90 * scale))
    mb = (int(120 * scale), int(90 * scale))
    if not (
        pixel_close(img.getpixel(ma), MARKER_A_RGB)
        and pixel_close(img.getpixel(mb), MARKER_B_RGB)
    ):
        raise RuntimeError(
            f"Pattern markers missing in reference: A={img.getpixel(ma)}, B={img.getpixel(mb)}"
        )
    return img, icc


def run_title_window_test(app_path: Path, tmp: Path) -> None:
    """Open a normal titled window and confirm the PDF filename adopts its title."""
    swift_src = tmp / "TitledWindow.swift"
    swift_bin = tmp / "titled_window"
    swift_src.write_text(
        "import AppKit\n"
        "let app = NSApplication.shared\n"
        "app.setActivationPolicy(.regular)\n"
        "let win = NSWindow(contentRect: NSRect(x: 200, y: 200, width: 420, height: 240), "
        "styleMask: [.titled, .closable], backing: .buffered, defer: false)\n"
        "win.title = \"InventedT04Title\"\n"
        "win.makeKeyAndOrderFront(nil)\n"
        "app.activate(ignoringOtherApps: true)\n"
        "app.run()\n",
        encoding="utf-8",
    )
    subprocess.run(["/usr/bin/swiftc", str(swift_src), "-o", str(swift_bin)], check=True)
    win_proc = subprocess.Popen([str(swift_bin)])
    try:
        time.sleep(0.8)
        out_dir = tmp / "title_out"
        cfg_dir = tmp / "cfg_title"
        status_file = tmp / "title_status.json"
        subprocess.run(
            [
                "/usr/bin/open",
                "-n",
                "-W",
                str(app_path),
                "--args",
                "--shot",
                "screen",
                "--out",
                str(out_dir),
                "--config-dir",
                str(cfg_dir),
                "--status-file",
                str(status_file),
            ],
            check=False,
            timeout=45,
        )
        st = json.loads(status_file.read_text(encoding="utf-8"))
        if not st.get("ok"):
            raise RuntimeError(f"Title shot failed: {st}")
        audit_stop_timeout(st, "title")
        pdf_name = Path(st["pdf_path"]).name
        if not pdf_name.startswith("InventedT04Title "):
            raise RuntimeError(
                f"Expected filename starting with 'InventedT04Title ', got '{pdf_name}'"
            )
        print(f"Frontmost title PASS: {pdf_name}")
    finally:
        win_proc.terminate()
        win_proc.wait(timeout=5)


def main() -> int:
    """Run all T04 Screen Shot checks."""
    print("=== T04: Screen Shot start-to-finish verification ===")
    check_no_screencapture_calls()
    app_path = get_app_path()
    if not os.environ.get("PANDASHOT_APP", "").strip():
        env = os.environ.copy()
        env["MACOSX_DEPLOYMENT_TARGET"] = "13.0"
        subprocess.run(["cargo", "test"], cwd=REPO_ROOT / "src-tauri", env=env, check=True)

    subprocess.run([str(PATTERN_BUILD)], check=True)
    stop_timeouts = 0

    with tempfile.TemporaryDirectory(prefix="pandashot_t04_") as tmp_name:
        tmp = Path(tmp_name)
        cfg_dir = tmp / "cfg"

        # First-launch permission probe.
        probe_out = tmp / "probe_out"
        probe_status = tmp / "probe_status.json"
        subprocess.run(
            [
                "/usr/bin/open",
                "-n",
                "-W",
                str(app_path),
                "--args",
                "--shot",
                "screen",
                "--out",
                str(probe_out),
                "--config-dir",
                str(cfg_dir),
                "--status-file",
                str(probe_status),
            ],
            check=False,
            timeout=45,
        )
        if not probe_status.is_file():
            raise RuntimeError("PandaShot.app wrote no status file on first probe.")
        pst = json.loads(probe_status.read_text(encoding="utf-8"))
        if pst.get("permission_denied"):
            pdfs = list(probe_out.rglob("*.pdf")) if probe_out.exists() else []
            if pdfs:
                raise RuntimeError(f"Permission denied still saved PDF: {pdfs}")
            print(
                json.dumps(
                    {
                        "status": "WAITING_OWNER_PERMISSION",
                        "app_path": str(app_path),
                        "message": pst.get("error"),
                        "pdfs_saved": 0,
                    },
                    indent=2,
                )
            )
            return 2
        if not pst.get("ok"):
            raise RuntimeError(f"Probe failed: {pst}")
        if pst.get("stop_timed_out"):
            stop_timeouts += 1
        audit_stop_timeout(pst, "probe")
        print(f"Permission probe PASS (stop_ms={pst.get('stop_ms')}, timed_out={pst.get('stop_timed_out')})")

        # Pattern test (plain + visible magenta test window).
        ready_file = tmp / "pattern_ready.json"
        pattern_proc = subprocess.Popen([str(PATTERN_BIN), "--ready-file", str(ready_file)])
        try:
            if not wait_for_file(ready_file, timeout=10.0):
                raise RuntimeError("PatternWindow did not become ready.")
            scale = float(json.loads(ready_file.read_text(encoding="utf-8"))["scale"])
            ref_img, ref_icc = take_ref(tmp / "ref.png", scale)

            # 1. Plain Screen Shot
            out1 = tmp / "missing_folder" / "sub"
            st1_path = tmp / "st1.json"
            subprocess.run(
                [
                    "/usr/bin/open",
                    "-n",
                    "-W",
                    str(app_path),
                    "--args",
                    "--shot",
                    "screen",
                    "--out",
                    str(out1),
                    "--config-dir",
                    str(cfg_dir),
                    "--status-file",
                    str(st1_path),
                ],
                check=False,
                timeout=45,
            )
            st1 = json.loads(st1_path.read_text(encoding="utf-8"))
            if not st1.get("ok"):
                raise RuntimeError(f"Pattern Screen Shot failed: {st1}")
            if st1.get("stop_timed_out"):
                stop_timeouts += 1
            audit_stop_timeout(st1, "pattern_plain")
            ok1, msg1 = compare_pdf_to_ref(Path(st1["pdf_path"]), ref_img, ref_icc, scale)
            if not ok1:
                raise RuntimeError(f"Plain Screen Shot mismatch: {msg1}")
            print(f"Pattern test + missing folder creation PASS: {msg1}")

            # 2. Screen Shot with visible magenta PandaShot test window on top.
            out2 = tmp / "with_win_out"
            st2_path = tmp / "st2.json"
            win_ready = tmp / "win_ready.json"
            proceed = tmp / "proceed.flag"
            open_proc = subprocess.Popen(
                [
                    "/usr/bin/open",
                    "-n",
                    "-W",
                    str(app_path),
                    "--args",
                    "--shot",
                    "screen",
                    "--out",
                    str(out2),
                    "--config-dir",
                    str(cfg_dir),
                    "--status-file",
                    str(st2_path),
                    "--test-visible-window",
                    "--window-ready",
                    str(win_ready),
                    "--proceed-file",
                    str(proceed),
                ]
            )
            if not wait_for_file(win_ready, timeout=10.0):
                open_proc.terminate()
                raise RuntimeError("Test visible window did not appear.")
            wid = int(json.loads(win_ready.read_text(encoding="utf-8"))["window_id"])
            if not check_window_listed(wid, BUNDLE_ID):
                proceed.write_text("go\n", encoding="utf-8")
                open_proc.wait(timeout=20)
                raise RuntimeError(f"Visible test window {wid} not in Quartz list.")
            ww_path = tmp / "with_win_ref.png"
            subprocess.run(["/usr/sbin/screencapture", "-x", str(ww_path)], check=True)
            ww_img, _ = load_rgb_and_icc(ww_path)
            cpx = ww_img.getpixel((ww_img.width // 2, ww_img.height // 2))
            if not (cpx[0] > 200 and cpx[1] < 80 and cpx[2] > 200):
                proceed.write_text("go\n", encoding="utf-8")
                open_proc.wait(timeout=20)
                raise RuntimeError(f"Magenta test window not visible in ref: {cpx}")
            proceed.write_text("go\n", encoding="utf-8")
            open_proc.wait(timeout=45)
            st2 = json.loads(st2_path.read_text(encoding="utf-8"))
            if not st2.get("ok"):
                raise RuntimeError(f"Visible-window Screen Shot failed: {st2}")
            if st2.get("stop_timed_out"):
                stop_timeouts += 1
            audit_stop_timeout(st2, "pattern_excluded_win")
            ok2, msg2 = compare_pdf_to_ref(Path(st2["pdf_path"]), ref_img, ref_icc, scale)
            if not ok2:
                raise RuntimeError(f"Visible-window Screen Shot mismatch: {msg2}")
            print(f"Visible-window exclusion PASS (wid={wid}, center={cpx}): {msg2}")

            # 3. Unwritable folder -> saved to unsaved/, zero files in unwritable dir.
            unwritable = tmp / "readonly_dir"
            unwritable.mkdir()
            unwritable.chmod(0o555)
            st3_path = tmp / "st3.json"
            try:
                subprocess.run(
                    [
                        "/usr/bin/open",
                        "-n",
                        "-W",
                        str(app_path),
                        "--args",
                        "--shot",
                        "screen",
                        "--out",
                        str(unwritable),
                        "--config-dir",
                        str(cfg_dir),
                        "--status-file",
                        str(st3_path),
                    ],
                    check=False,
                    timeout=45,
                )
            finally:
                unwritable.chmod(0o755)
            st3 = json.loads(st3_path.read_text(encoding="utf-8"))
            if not st3.get("ok") or not st3.get("saved_to_unsaved") or not st3.get("folder_warning"):
                raise RuntimeError(f"Unwritable folder fallback failed: {st3}")
            if st3.get("stop_timed_out"):
                stop_timeouts += 1
            audit_stop_timeout(st3, "unwritable_fallback")
            if list(unwritable.iterdir()):
                raise RuntimeError(f"Unwritable dir not empty: {list(unwritable.iterdir())}")
            saved_path = Path(st3["pdf_path"])
            if not saved_path.is_file() or "unsaved" not in saved_path.parts:
                raise RuntimeError(f"Fallback PDF not in unsaved/: {saved_path}")
            ok3, msg3 = compare_pdf_to_ref(saved_path, ref_img, ref_icc, scale)
            if not ok3:
                raise RuntimeError(f"Fallback PDF mismatch: {msg3}")
            print(f"Unwritable folder recovery PASS: saved to {saved_path.name}")
        finally:
            pattern_proc.terminate()
            try:
                pattern_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pattern_proc.kill()

        # 4. Frontmost non-PandaShot window title.
        run_title_window_test(app_path, tmp)

    print(f"T04 stop_timeouts={stop_timeouts}")
    print("PASS: T04 automated Screen Shot checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
