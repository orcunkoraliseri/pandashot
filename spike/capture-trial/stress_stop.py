"""Stress-test PandaShotCaptureTrial stopCapture teardown across 30 launches."""

from __future__ import annotations

import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

TOTAL_LAUNCHES = 30
LAUNCH_TIMEOUT_SECONDS = 15


def read_log_lines(log_path: Path) -> list[str]:
    """Read non-empty lines from the JSONL stop log.

    Args:
        log_path: Path to ``spike/capture-trial/out/stop-log.jsonl``.

    Returns:
        List of stripped non-empty lines, or an empty list if absent.
    """
    if not log_path.is_file():
        return []
    text = log_path.read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.strip()]


def print_summary(
    attempted: int,
    successes: int,
    stop_timeouts: int,
    stop_errors: int,
    other_failures: int,
    waited_count: int,
    stop_times: list[tuple[int, float]],
) -> None:
    """Print the formatted summary for the stress test run.

    Args:
        attempted: Number of launches attempted.
        successes: Number of fully clean launches.
        stop_timeouts: Number of launches where stop_timed_out was true.
        stop_errors: Number of launches with a non-null stop_error.
        other_failures: Number of launches failing for any other reason.
        waited_count: Launches where frame arrived before startCapture returned.
        stop_times: List of (launch_index, stop_ms) tuples collected.
    """
    print("=== 30-Launch Stress Summary ===")
    print(f"launches_attempted: {attempted}/{TOTAL_LAUNCHES}")
    print(f"successes: {successes}")
    print(f"stop_timeouts: {stop_timeouts}")
    print(f"stop_errors: {stop_errors}")
    print(f"other_failures: {other_failures}")
    print(f"waited_for_start_handler_count: {waited_count}")
    if stop_times:
        values = [ms for _, ms in stop_times]
        slow_idx, slow_ms = max(stop_times, key=lambda item: item[1])
        print(f"min_stop_ms: {min(values):.2f}")
        print(f"median_stop_ms: {statistics.median(values):.2f}")
        print(f"slowest_stop_ms: {slow_ms:.2f} (launch {slow_idx})")
    else:
        print("min_stop_ms: n/a")
        print("median_stop_ms: n/a")
        print("slowest_stop_ms: n/a")


def main() -> int:
    """Launch PandaShotCaptureTrial 30 times without --show-window and verify logs."""
    trial_dir = Path(__file__).resolve().parent
    capture_app = trial_dir / "build" / "PandaShotCaptureTrial.app"
    stop_log = trial_dir / "out" / "stop-log.jsonl"

    if not capture_app.is_dir():
        print(f"FAIL: Built app not found at {capture_app}", file=sys.stderr)
        return 1

    prev_lines = read_log_lines(stop_log)
    expected_count = len(prev_lines)

    attempted = 0
    successes = 0
    stop_timeouts = 0
    stop_errors = 0
    other_failures = 0
    waited_count = 0
    stop_times: list[tuple[int, float]] = []

    with tempfile.TemporaryDirectory(prefix="pandashot_t00_stress_") as tmp_name:
        tmp = Path(tmp_name)
        for idx in range(1, TOTAL_LAUNCHES + 1):
            attempted = idx
            cap_path = tmp / f"cap_{idx}.png"
            status_path = tmp / f"status_{idx}.json"
            cmd = [
                "/usr/bin/open",
                "-n",
                "-W",
                str(capture_app),
                "--args",
                "--out",
                str(cap_path),
                "--status",
                str(status_path),
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=LAUNCH_TIMEOUT_SECONDS,
                )
            except subprocess.TimeoutExpired:
                other_failures += 1
                print(
                    f"Run {idx}/{TOTAL_LAUNCHES}: FAIL launch timed out after "
                    f"{LAUNCH_TIMEOUT_SECONDS}s"
                )
                print_summary(
                    attempted,
                    successes,
                    stop_timeouts,
                    stop_errors,
                    other_failures,
                    waited_count,
                    stop_times,
                )
                return 1

            if proc.returncode != 0:
                other_failures += 1
                print(
                    f"Run {idx}/{TOTAL_LAUNCHES}: FAIL returncode={proc.returncode} "
                    f"stderr={proc.stderr.strip()}"
                )
                print_summary(
                    attempted,
                    successes,
                    stop_timeouts,
                    stop_errors,
                    other_failures,
                    waited_count,
                    stop_times,
                )
                return 1

            if not status_path.is_file():
                other_failures += 1
                print(f"Run {idx}/{TOTAL_LAUNCHES}: FAIL missing status file")
                print_summary(
                    attempted,
                    successes,
                    stop_timeouts,
                    stop_errors,
                    other_failures,
                    waited_count,
                    stop_times,
                )
                return 1

            if not cap_path.is_file() or cap_path.stat().st_size == 0:
                other_failures += 1
                print(f"Run {idx}/{TOTAL_LAUNCHES}: FAIL missing or empty PNG")
                print_summary(
                    attempted,
                    successes,
                    stop_timeouts,
                    stop_errors,
                    other_failures,
                    waited_count,
                    stop_times,
                )
                return 1

            status = json.loads(status_path.read_text(encoding="utf-8"))
            stop_timed_out = status.get("stop_timed_out")
            stop_error = status.get("stop_error")
            stop_ms = status.get("stop_ms")
            waited = bool(status.get("waited_for_start_handler", False))
            if waited:
                waited_count += 1
            if isinstance(stop_ms, (int, float)) and not isinstance(stop_ms, bool):
                stop_times.append((idx, float(stop_ms)))

            cur_lines = read_log_lines(stop_log)
            grew_by = len(cur_lines) - expected_count
            log_entry: dict[str, object] | None = None
            if grew_by == 1:
                expected_count = len(cur_lines)
                log_entry = json.loads(cur_lines[-1])

            status_ok = (
                status.get("ok") is True
                and status.get("permission_denied") is False
                and stop_timed_out is False
                and stop_error is None
                and isinstance(stop_ms, (int, float))
                and not isinstance(stop_ms, bool)
            )
            log_ok = (
                log_entry is not None
                and log_entry.get("build_stamp") == status.get("build_stamp")
                and log_entry.get("ok") is True
                and log_entry.get("stop_timed_out") is False
                and log_entry.get("stop_error") is None
            )

            if stop_timed_out is True or (
                log_entry is not None and log_entry.get("stop_timed_out") is True
            ):
                stop_timeouts += 1
            if stop_error is not None or (
                log_entry is not None and log_entry.get("stop_error") is not None
            ):
                stop_errors += 1

            print(
                f"Run {idx}/{TOTAL_LAUNCHES}: ok={status.get('ok')} "
                f"stop_timed_out={stop_timed_out} stop_error={stop_error!r} "
                f"stop_ms={stop_ms} waited_for_start_handler={waited} "
                f"log_grew_by={grew_by}"
            )

            if not (status_ok and log_ok):
                if stop_timed_out is not True and stop_error is None:
                    other_failures += 1
                print(
                    f"FAIL on launch {idx}: status={status} log_entry={log_entry}",
                    file=sys.stderr,
                )
                print_summary(
                    attempted,
                    successes,
                    stop_timeouts,
                    stop_errors,
                    other_failures,
                    waited_count,
                    stop_times,
                )
                return 1

            successes += 1

    print_summary(
        attempted,
        successes,
        stop_timeouts,
        stop_errors,
        other_failures,
        waited_count,
        stop_times,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
