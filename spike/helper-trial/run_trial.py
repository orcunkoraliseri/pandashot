"""T00 helper-trial runner: suites (a), (b), (c), (d), and panel-in-picture check."""

from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HELPER_DIR = REPO_ROOT / "spike" / "helper-trial"
BUILD_SH = HELPER_DIR / "build.sh"
APP_PATH = HELPER_DIR / "build" / "PandaShotHelperTrial.app"
PARENT_BIN = APP_PATH / "Contents" / "MacOS" / "PandaShotHelperTrial"
HELPER_BIN = APP_PATH / "Contents" / "MacOS" / "pandashot-helper-trial-worker"
PATTERN_BUILD = REPO_ROOT / "spike" / "pattern-window" / "build.sh"
PATTERN_BIN = REPO_ROOT / "spike" / "pattern-window" / "build" / "pattern-window"
TRIAL_LOG = HELPER_DIR / "out" / "trial-log.jsonl"
BUNDLE_ID = "org.pandashot.t00-helper-trial"

MARKER_A_RGB = (18, 173, 229)
MARKER_B_RGB = (229, 77, 18)
LOG_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})")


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


def append_log(record: dict[str, object]) -> None:
    """Append one JSON record to spike/helper-trial/out/trial-log.jsonl.

    Args:
        record: JSON-serializable result record.
    """
    TRIAL_LOG.parent.mkdir(parents=True, exist_ok=True)
    with TRIAL_LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def load_rgb_and_icc(path: Path) -> tuple[Image.Image, bytes]:
    """Load an image as RGB alongside its raw embedded ICC profile bytes.

    Args:
        path: PNG path to read.

    Returns:
        Tuple of (RGB Image, raw ICC bytes).
    """
    with Image.open(path) as img:
        return img.convert("RGB"), img.info.get("icc_profile", b"")


def compare_images_exact(
    ref_img: Image.Image,
    ref_icc: bytes,
    cand_img: Image.Image,
    cand_icc: bytes,
) -> tuple[bool, str]:
    """Compare raw RGB pixels and raw ICC bytes with zero tolerance.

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
                    y_pos, x_pos = divmod(idx // 3, width)
                    first_diff = (
                        f"({x_pos},{y_pos}) ref={(r0, g0, b0)} cand={(r1, g1, b1)}"
                    )
    icc_eq = ref_icc == cand_icc
    if diff_pixels == 0 and icc_eq:
        return True, f"0 pixel diffs, ICC equal ({len(ref_icc)} bytes)"
    return (
        False,
        f"diff_pixels={diff_pixels}, max_diff={max_diff}, "
        f"first_diff={first_diff}, icc_equal={icc_eq} "
        f"(ref={len(ref_icc)}B, cand={len(cand_icc)}B)",
    )


def pixel_close(
    actual: tuple[int, int, int], expected: tuple[int, int, int], tol: int = 8
) -> bool:
    """Return True if RGB channels are all within tol of expected.

    Args:
        actual: Sampled RGB pixel.
        expected: Target RGB pixel.
        tol: Per-channel tolerance for marker verification.

    Returns:
        True when within tolerance.
    """
    return all(abs(a - e) <= tol for a, e in zip(actual, expected))


def wait_for_file(path: Path, timeout: float = 15.0) -> bool:
    """Wait until path exists and is non-empty or timeout expires.

    Args:
        path: Target file path.
        timeout: Seconds to wait.

    Returns:
        True if file appeared with content.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            return True
        time.sleep(0.05)
    return False


def is_pid_alive(pid: int) -> bool:
    """Return True if a process with pid is currently alive.

    Args:
        pid: POSIX process ID.

    Returns:
        True if alive.
    """
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def wait_pid_gone(pid: int, timeout: float = 3.0) -> bool:
    """Poll until process pid is no longer alive.

    Args:
        pid: POSIX process ID.
        timeout: Maximum seconds to wait.

    Returns:
        True if process is confirmed gone before timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_pid_alive(pid):
            return True
        time.sleep(0.05)
    return not is_pid_alive(pid)


def check_window_on_screen(window_id: int, bundle_id: str) -> bool:
    """Return True if window_id is in Quartz on-screen window list for bundle_id.

    Args:
        window_id: CGWindowID to check.
        bundle_id: Expected owner bundle identifier.

    Returns:
        True when listed on screen.
    """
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


def wait_window_state(
    window_id: int, bundle_id: str, expected_on_screen: bool, timeout: float = 4.0
) -> bool:
    """Poll until window_id matches expected on-screen visibility.

    Args:
        window_id: CGWindowID to check.
        bundle_id: Expected owner bundle identifier.
        expected_on_screen: Desired visibility state.
        timeout: Maximum wait in seconds.

    Returns:
        True if expected state observed within timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check_window_on_screen(window_id, bundle_id) == expected_on_screen:
            return True
        time.sleep(0.08)
    return False


def verify_replayd_stop(
    exit_local: str, helper_pid: int, wait_s: float = 2.5
) -> tuple[bool, float | None, list[str]]:
    """Verify via unified replayd logs that the stream stopped within 2 s of exit.

    Args:
        exit_local: Local timestamp string YYYY-MM-DD HH:MM:SS.SSS.
        helper_pid: PID of the exited helper process.
        wait_s: Seconds to wait for replayd teardown entries to flush.

    Returns:
        Tuple of (ok, delta_seconds_from_exit, matched_lines).
    """
    time.sleep(wait_s)
    exit_dt = datetime.strptime(exit_local, "%Y-%m-%d %H:%M:%S.%f")
    start_str = (exit_dt - timedelta(seconds=1.0)).strftime("%Y-%m-%d %H:%M:%S")
    end_str = (exit_dt + timedelta(seconds=4.0)).strftime("%Y-%m-%d %H:%M:%S")
    proc = subprocess.run(
        [
            "/usr/bin/log",
            "show",
            "--start",
            start_str,
            "--end",
            end_str,
            "--style",
            "compact",
            "--predicate",
            'process == "replayd"',
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    keywords = (
        "stopAllStreamsWithError",
        "applicationDisconnected",
        "removeStream",
        "stopStream",
        "Did stop stream",
        "SCStream stopped",
        "Removing client",
        "Invalidating",
    )
    pid_str = str(helper_pid)
    matched: list[str] = []
    best_delta: float | None = None
    for line in proc.stdout.splitlines():
        if not (
            any(k in line for k in keywords)
            or pid_str in line
            or "pandashot-helper-trial-worker" in line
        ):
            continue
        if (
            "stopAllStreamsWithError" in line
            or "applicationDisconnected" in line
            or "Invalidating" in line
            or "removeStream" in line
            or "stopStream" in line
        ):
            matched.append(line.strip())
            m = LOG_TS_RE.match(line)
            if m:
                line_dt = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f")
                delta = (line_dt - exit_dt).total_seconds()
                if -0.5 <= delta <= 2.0:
                    if best_delta is None or delta < best_delta:
                        best_delta = delta
    if best_delta is not None:
        return True, round(best_delta, 3), matched[:8]
    return False, None, matched[:8]


class ParentController:
    """File-based IPC controller for a running PandaShotHelperTrial.app instance."""

    def __init__(self, control_dir: Path) -> None:
        """Initialize the controller for a control directory.

        Args:
            control_dir: Directory monitored by the running parent app.
        """
        self.control_dir = control_dir
        self.seq = 0
        self.proc: subprocess.Popen[bytes] | None = None
        self.panel_window_id = 0
        self.parent_pid = 0

    def start(self) -> dict[str, object]:
        """Launch PandaShotHelperTrial.app with open -n and wait for readiness.

        Returns:
            Parsed parent_ready.json dictionary.
        """
        self.control_dir.mkdir(parents=True, exist_ok=True)
        ready_path = self.control_dir / "parent_ready.json"
        if ready_path.exists():
            ready_path.unlink()
        self.proc = subprocess.Popen(
            [
                "/usr/bin/open",
                "-n",
                "-W",
                str(APP_PATH),
                "--args",
                "--control-dir",
                str(self.control_dir),
            ]
        )
        if not wait_for_file(ready_path, timeout=12.0):
            raise RuntimeError("Parent app did not write parent_ready.json")
        info = json.loads(ready_path.read_text(encoding="utf-8"))
        self.panel_window_id = int(info["panel_window_id"])
        self.parent_pid = int(info["pid"])
        return info

    def send(self, payload: dict[str, object], timeout: float = 25.0) -> dict[str, object]:
        """Send one command JSON and wait for its matching response JSON.

        Args:
            payload: Command object containing an 'action' key.
            timeout: Maximum wait time in seconds.

        Returns:
            Parsed response JSON dictionary.
        """
        self.seq += 1
        tag = f"{self.seq:04d}"
        cmd_tmp = self.control_dir / f"tmp_{tag}.json"
        cmd_path = self.control_dir / f"cmd_{tag}.json"
        resp_path = self.control_dir / f"resp_{tag}.json"
        cmd_tmp.write_text(json.dumps(payload), encoding="utf-8")
        cmd_tmp.rename(cmd_path)
        if not wait_for_file(resp_path, timeout=timeout):
            raise RuntimeError(f"Timed out waiting for response to {payload}")
        resp = json.loads(resp_path.read_text(encoding="utf-8"))
        resp_path.unlink(missing_ok=True)
        return resp

    def quit(self) -> None:
        """Ask parent app to exit and wait for process termination."""
        if self.proc is None:
            return
        try:
            self.send({"action": "quit"}, timeout=5.0)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=8.0)
        except subprocess.TimeoutExpired:
            if self.parent_pid > 0:
                os.kill(self.parent_pid, 15)
            self.proc.wait(timeout=5.0)
        if self.parent_pid > 0:
            wait_pid_gone(self.parent_pid, timeout=3.0)
        self.proc = None


def take_reference(path: Path, scale: float) -> tuple[Image.Image, bytes]:
    """Capture a reference PNG via screencapture -x and check pattern markers.

    Args:
        path: Output PNG path.
        scale: Backing scale factor of PatternWindow.

    Returns:
        Tuple of (RGB Image, ICC bytes).
    """
    proc = subprocess.run(
        ["/usr/sbin/screencapture", "-x", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not path.is_file():
        raise RuntimeError(f"screencapture -x failed: {proc.stderr}")
    img, icc = load_rgb_and_icc(path)
    marker_a = (int(70 * scale), int(90 * scale))
    marker_b = (int(120 * scale), int(90 * scale))
    if not (
        pixel_close(img.getpixel(marker_a), MARKER_A_RGB)
        and pixel_close(img.getpixel(marker_b), MARKER_B_RGB)
    ):
        raise RuntimeError(
            f"Pattern markers missing in ref: A={img.getpixel(marker_a)}, "
            f"B={img.getpixel(marker_b)}"
        )
    return img, icc


def run_one_capture(
    ctrl: ParentController,
    tmp: Path,
    scale: float,
    suite: str,
    idx: int,
    mode: str,
    timeout_stats: dict[str, int],
) -> dict[str, object]:
    """Execute hide->ref->show->prove-on-screen->helper capture->verify cycle.

    Args:
        ctrl: Running ParentController.
        tmp: Temp directory for images.
        scale: Backing scale factor.
        suite: Suite identifier ('probe', 'a', 'b', 'c', 'd').
        idx: 1-based capture index within suite.
        mode: Helper mode ('normal', 'exit_without_stop', 'hang_after_ready').
        timeout_stats: Mutable dict counting stop timeouts.

    Returns:
        Structured result dictionary.
    """
    ctrl.send({"action": "hide_panel"})
    if not wait_window_state(ctrl.panel_window_id, BUNDLE_ID, False, timeout=4.0):
        raise RuntimeError(f"[{suite} #{idx}] Panel failed to hide")
    time.sleep(0.15)
    ref_path = tmp / f"{suite}_{idx}_ref.png"
    ref_img, ref_icc = take_reference(ref_path, scale)

    show_resp = ctrl.send({"action": "show_panel"})
    ctrl.panel_window_id = int(show_resp["panel_window_id"])
    if not wait_window_state(ctrl.panel_window_id, BUNDLE_ID, True, timeout=4.0):
        raise RuntimeError(f"[{suite} #{idx}] Panel failed to appear on screen")
    time.sleep(0.15)

    out_png = tmp / f"{suite}_{idx}_cap.png"
    cap_resp = ctrl.send(
        {
            "action": "capture",
            "out_png": str(out_png),
            "mode": mode,
            "expect_panel": True,
        },
        timeout=25.0,
    )
    hstatus = cap_resp.get("helper_status") or {}
    helper_pid = int(cap_resp.get("helper_pid", 0))
    gone = wait_pid_gone(helper_pid, timeout=3.0)
    if not gone:
        raise RuntimeError(f"[{suite} #{idx}] Helper PID {helper_pid} still alive!")

    if hstatus.get("permission_denied"):
        return {
            "suite": suite,
            "idx": idx,
            "permission_denied": True,
            "raw": cap_resp,
        }

    if not cap_resp.get("ok"):
        raise RuntimeError(f"[{suite} #{idx}] Capture failed: {cap_resp}")

    cand_img, cand_icc = load_rgb_and_icc(out_png)
    ok, msg = compare_images_exact(ref_img, ref_icc, cand_img, cand_icc)
    if not ok:
        raise RuntimeError(f"[{suite} #{idx}] PIXEL/ICC MISMATCH: {msg}")

    stop_timed_out = bool(hstatus.get("stop_timed_out", False))
    replayd_ok: bool | None = None
    replayd_delta: float | None = None
    replayd_lines: list[str] = []

    if stop_timed_out or mode in ("exit_without_stop", "hang_after_ready"):
        if stop_timed_out:
            timeout_stats["stop_timeouts"] += 1
        replayd_ok, replayd_delta, replayd_lines = verify_replayd_stop(
            str(cap_resp["helper_exit_local"]),
            helper_pid,
            wait_s=2.5,
        )
        if not replayd_ok:
            raise RuntimeError(
                f"[{suite} #{idx}] replayd did NOT show stream stop within 2.0 s of "
                f"helper exit (pid={helper_pid}, exit={cap_resp['helper_exit_local']}, "
                f"lines={replayd_lines})"
            )

    if mode == "hang_after_ready" and not cap_resp.get("force_ended"):
        raise RuntimeError(
            f"[{suite} #{idx}] hang_after_ready was NOT force-ended: {cap_resp}"
        )

    rec: dict[str, object] = {
        "suite": suite,
        "idx": idx,
        "mode": mode,
        "ok": True,
        "compare": msg,
        "helper_pid": helper_pid,
        "helper_gone": gone,
        "helper_exit_code": cap_resp.get("helper_exit_code"),
        "force_ended": cap_resp.get("force_ended"),
        "force_reason": cap_resp.get("force_reason"),
        "stop_called": hstatus.get("stop_called"),
        "stop_timed_out": stop_timed_out,
        "stop_error": hstatus.get("stop_error"),
        "stop_ms": hstatus.get("stop_ms"),
        "icc_source": hstatus.get("icc_source"),
        "frame_icc_source": hstatus.get("frame_icc_source"),
        "anchor_window_id": hstatus.get("anchor_window_id"),
        "excluded_window_count": hstatus.get("excluded_window_count"),
        "launch_local": cap_resp.get("launch_local"),
        "image_ready_local": cap_resp.get("image_ready_local"),
        "helper_exit_local": cap_resp.get("helper_exit_local"),
        "replayd_ok": replayd_ok,
        "replayd_delta_s": replayd_delta,
        "replayd_lines": replayd_lines,
    }
    append_log(rec)
    return rec


def main() -> int:
    """Run T00 helper-trial permission probe and suites (a), (b), (c), (d)."""
    probe_only = "--probe-only" in sys.argv
    subprocess.run([str(PATTERN_BUILD)], check=True)
    subprocess.run([str(BUILD_SH)], check=True)
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(APP_PATH)],
        check=True,
    )

    timeout_stats = {"stop_timeouts": 0}
    with tempfile.TemporaryDirectory(prefix="pandashot_helper_trial_") as tmp_name:
        tmp = Path(tmp_name)
        ready_file = tmp / "pattern_ready.json"
        pattern_proc = subprocess.Popen(
            [str(PATTERN_BIN), "--ready-file", str(ready_file)]
        )
        ctrl: ParentController | None = None
        try:
            if not wait_for_file(ready_file, timeout=10.0):
                print("FAIL: PatternWindow did not become ready.", file=sys.stderr)
                return 1
            scale = float(json.loads(ready_file.read_text(encoding="utf-8"))["scale"])

            ctrl = ParentController(tmp / "ctrl_0")
            ctrl.start()

            # Permission probe first (must succeed via parent app permission only).
            probe = run_one_capture(ctrl, tmp, scale, "probe", 1, "normal", timeout_stats)
            if probe.get("permission_denied"):
                out_dir = tmp / "direct_probe.png"
                direct = ctrl.send(
                    {"action": "direct_capture", "out_png": str(out_dir)},
                    timeout=15.0,
                )
                print(
                    json.dumps(
                        {
                            "status": "PERMISSION_DENIED_HELPER",
                            "app_path": str(APP_PATH),
                            "direct_probe": direct,
                            "helper_probe": probe.get("raw"),
                        },
                        indent=2,
                        sort_keys=True,
                    )
                )
                return 2

            print(
                f"Permission probe PASS: {probe['compare']} "
                f"(stop_ms={probe['stop_ms']}, stop_timed_out={probe['stop_timed_out']})"
            )
            if probe_only:
                return 0

            # Negative self-test: prove comparator fails when panel is in the picture.
            ctrl.send({"action": "hide_panel"})
            if not wait_window_state(ctrl.panel_window_id, BUNDLE_ID, False):
                raise RuntimeError("Panel failed to hide for negative test")
            time.sleep(0.15)
            hidden_ref, hidden_icc = take_reference(tmp / "neg_hidden.png", scale)

            show_resp = ctrl.send({"action": "show_panel"})
            ctrl.panel_window_id = int(show_resp["panel_window_id"])
            if not wait_window_state(ctrl.panel_window_id, BUNDLE_ID, True):
                raise RuntimeError("Panel failed to show for negative test")
            time.sleep(0.15)
            shown_ref_path = tmp / "neg_shown.png"
            subprocess.run(["/usr/sbin/screencapture", "-x", str(shown_ref_path)], check=True)
            shown_img, shown_icc = load_rgb_and_icc(shown_ref_path)
            cx, cy = shown_img.width // 2, shown_img.height // 2
            cpx = shown_img.getpixel((cx, cy))
            if not (cpx[0] > 200 and cpx[1] < 80 and cpx[2] > 200):
                raise RuntimeError(
                    f"Colored panel not visible in negative-test reference: center={cpx}"
                )
            neg_eq, neg_msg = compare_images_exact(
                hidden_ref, hidden_icc, shown_img, shown_icc
            )
            if neg_eq:
                raise RuntimeError("Negative test failed: comparator accepted panel!")
            print(f"Negative self-test PASS: panel in picture rejected ({neg_msg})")

            # Suite (a): 30 captures from one open parent.
            print("=== Suite (a): 30 captures from one open parent ===")
            a_stops: list[float] = []
            a_timeouts = 0
            for idx in range(1, 31):
                rec = run_one_capture(ctrl, tmp, scale, "a", idx, "normal", timeout_stats)
                a_stops.append(float(rec["stop_ms"]))
                if rec["stop_timed_out"]:
                    a_timeouts += 1
                    print(
                        f"  a[{idx:02d}]: EXACT, STOP_TIMEOUT ({rec['stop_ms']} ms), "
                        f"replayd_delta={rec['replayd_delta_s']} s"
                    )
            print(
                f"Suite (a) PASS: 30/30 exact, stop_timeouts={a_timeouts}, "
                f"min={min(a_stops):.2f}ms, max={max(a_stops):.2f}ms"
            )
            ctrl.quit()
            ctrl = None

            # Suite (b): 10 rounds of quit, rebuild, sign, start, capture.
            print("=== Suite (b): 10 quit/rebuild/sign/start/capture rounds ===")
            b_stops: list[float] = []
            b_timeouts = 0
            prev_hash = sha256_file(HELPER_BIN)
            for idx in range(1, 11):
                subprocess.run([str(BUILD_SH)], check=True)
                new_hash = sha256_file(HELPER_BIN)
                if new_hash == prev_hash:
                    raise RuntimeError(f"Helper binary hash unchanged on round {idx}")
                prev_hash = new_hash

                ctrl = ParentController(tmp / f"ctrl_b_{idx}")
                ctrl.start()
                rec = run_one_capture(ctrl, tmp, scale, "b", idx, "normal", timeout_stats)
                b_stops.append(float(rec["stop_ms"]))
                if rec["stop_timed_out"]:
                    b_timeouts += 1
                    print(
                        f"  b[{idx:02d}]: EXACT, STOP_TIMEOUT ({rec['stop_ms']} ms), "
                        f"replayd_delta={rec['replayd_delta_s']} s"
                    )
                else:
                    print(f"  b[{idx:02d}]: EXACT, stop_ms={rec['stop_ms']} ms")
                ctrl.quit()
                ctrl = None
            print(
                f"Suite (b) PASS: 10/10 exact, stop_timeouts={b_timeouts}, "
                f"min={min(b_stops):.2f}ms, max={max(b_stops):.2f}ms"
            )

            # Suite (c): 3 captures where helper exits without stopping stream.
            print("=== Suite (c): 3 exit_without_stop captures ===")
            ctrl = ParentController(tmp / "ctrl_cd")
            ctrl.start()
            c_deltas: list[float | None] = []
            for idx in range(1, 4):
                rec = run_one_capture(
                    ctrl, tmp, scale, "c", idx, "exit_without_stop", timeout_stats
                )
                c_deltas.append(rec["replayd_delta_s"])
                print(
                    f"  c[{idx}]: EXACT, exit_code={rec['helper_exit_code']}, "
                    f"replayd_delta={rec['replayd_delta_s']} s"
                )
            rec_c_post = run_one_capture(
                ctrl, tmp, scale, "c_post", 1, "normal", timeout_stats
            )
            print(f"  c_post: EXACT, stop_ms={rec_c_post['stop_ms']} ms")
            print(f"Suite (c) PASS: 3/3 exact, replayd_deltas={c_deltas}")

            # Suite (d): 3 captures where helper hangs and must be force-ended.
            print("=== Suite (d): 3 hang_after_ready captures (force-ended at 5 s) ===")
            d_deltas: list[float | None] = []
            for idx in range(1, 4):
                rec = run_one_capture(
                    ctrl, tmp, scale, "d", idx, "hang_after_ready", timeout_stats
                )
                d_deltas.append(rec["replayd_delta_s"])
                print(
                    f"  d[{idx}]: EXACT, force_ended={rec['force_ended']} "
                    f"({rec['force_reason']}), replayd_delta={rec['replayd_delta_s']} s"
                )
            rec_d_post = run_one_capture(
                ctrl, tmp, scale, "d_post", 1, "normal", timeout_stats
            )
            print(f"  d_post: EXACT, stop_ms={rec_d_post['stop_ms']} ms")
            print(f"Suite (d) PASS: 3/3 exact, replayd_deltas={d_deltas}")

            ctrl.quit()
            ctrl = None
            print(
                f"ALL HELPER TRIAL SUITES PASSED. "
                f"Total unexpected stop_timeouts={timeout_stats['stop_timeouts']}."
            )
            return 0
        finally:
            if ctrl is not None:
                ctrl.quit()
            pattern_proc.terminate()
            try:
                pattern_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pattern_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
