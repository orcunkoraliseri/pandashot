"""Shared GUI test controller for T06a, T06b, T07a, and T07b checks."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import time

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
PATTERN_LOW_SRC = REPO_ROOT / "checks" / "pattern_helper_low.swift"
PATTERN_LOW_BIN = REPO_ROOT / "checks" / "build" / "pattern_helper_low"
HOTKEY_HOLDER_SRC = REPO_ROOT / "checks" / "hotkey_holder.swift"
HOTKEY_HOLDER_BIN = REPO_ROOT / "checks" / "build" / "hotkey_holder"
BUNDLE_ID = "org.pandashot.desktop"


def get_app_path() -> Path:
    """Return target PandaShot.app path from PANDASHOT_APP or default build output.

    Returns:
        Path to `.app` bundle.
    """
    override = os.environ.get("PANDASHOT_APP", "").strip()
    return Path(override) if override else DEFAULT_APP


def ensure_helpers_built() -> None:
    """Compile pattern_helper_low and hotkey_holder if missing or outdated."""
    PATTERN_LOW_BIN.parent.mkdir(parents=True, exist_ok=True)
    if (
        not PATTERN_LOW_BIN.is_file()
        or PATTERN_LOW_SRC.stat().st_mtime > PATTERN_LOW_BIN.stat().st_mtime
    ):
        subprocess.run(
            [
                "/usr/bin/swiftc",
                "-O",
                "-parse-as-library",
                "-framework",
                "AppKit",
                "-framework",
                "CoreGraphics",
                str(PATTERN_LOW_SRC),
                "-o",
                str(PATTERN_LOW_BIN),
            ],
            check=True,
        )
    if (
        not HOTKEY_HOLDER_BIN.is_file()
        or HOTKEY_HOLDER_SRC.stat().st_mtime > HOTKEY_HOLDER_BIN.stat().st_mtime
    ):
        subprocess.run(
            [
                "/usr/bin/swiftc",
                "-O",
                "-framework",
                "AppKit",
                "-framework",
                "Carbon",
                str(HOTKEY_HOLDER_SRC),
                "-o",
                str(HOTKEY_HOLDER_BIN),
            ],
            check=True,
        )


def wait_for_file(path: Path, timeout: float = 12.0) -> bool:
    """Poll until path exists and is non-empty.

    Args:
        path: File path to wait for.
        timeout: Seconds before giving up.

    Returns:
        True when file appeared.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            return True
        time.sleep(0.05)
    return False


def wait_ui(client: "AppClient", key: str, want: object, timeout: float = 8.0) -> dict:
    """Poll get_state until ui[key] == want; raise on timeout. Returns the ui state."""
    deadline = time.monotonic() + timeout
    ui: dict = {}
    while time.monotonic() < deadline:
        ui = client.send({"action": "get_state"})["ui"]
        if ui.get(key) == want:
            return ui
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {key}={want!r}: {ui}")


def get_frontmost_bundle_id() -> str:
    """Return bundle identifier of the currently frontmost macOS application.

    Returns:
        Bundle identifier string.
    """
    proc = subprocess.run(
        ["/usr/bin/swift", "-"],
        input=(
            "import AppKit\n"
            "print(NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? \"\")\n"
        ),
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    return proc.stdout.strip()


def get_window_layer(window_id: int, bundle_id: str) -> int | None:
    """Return kCGWindowLayer for an on-screen Quartz window owned by bundle_id.

    Args:
        window_id: CGWindowID.
        bundle_id: Owning application bundle identifier.

    Returns:
        Window layer integer, or None if not on screen.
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
        "    let pid = (win[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value ?? 0\n"
        "    let app = NSRunningApplication(processIdentifier: pid)\n"
        "    if app?.bundleIdentifier == targetBundle {\n"
        "      let layer = (win[kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0\n"
        "      print(layer)\n"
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
    if proc.returncode == 0 and proc.stdout.strip():
        return int(proc.stdout.strip())
    return None


class AppClient:
    """File-IPC client for a running PandaShot.app started with --test-control-dir."""

    def __init__(self, app_path: Path, cfg_dir: Path, ctrl_dir: Path) -> None:
        """Initialize the client.

        Args:
            app_path: Path to PandaShot.app bundle.
            cfg_dir: Isolated config directory for settings.json and unsaved/.
            ctrl_dir: Test control command directory.
        """
        self.app_path = app_path
        self.cfg_dir = cfg_dir
        self.ctrl_dir = ctrl_dir
        self.seq = 0
        self.proc: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        """Launch PandaShot.app via open -n and wait until IPC responds."""
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.ctrl_dir.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            [
                "/usr/bin/open",
                "-n",
                "-W",
                str(self.app_path),
                "--args",
                "--config-dir",
                str(self.cfg_dir),
                "--test-control-dir",
                str(self.ctrl_dir),
            ]
        )
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            try:
                resp = self.send({"action": "get_state"}, timeout=3.0)
                if resp.get("ok"):
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("PandaShot.app did not respond to test control IPC.")

    def send(self, payload: dict[str, object], timeout: float = 45.0) -> dict[str, object]:
        """Send one JSON command and wait for its matching response.

        Args:
            payload: Command dictionary.
            timeout: Seconds to wait.

        Returns:
            Parsed JSON response dictionary.
        """
        self.seq += 1
        tag = f"{self.seq:04d}"
        tmp_path = self.ctrl_dir / f"tmp_{tag}.json"
        cmd_path = self.ctrl_dir / f"cmd_{tag}.json"
        resp_path = self.ctrl_dir / f"resp_{tag}.json"
        tmp_path.write_text(json.dumps(payload), encoding="utf-8")
        tmp_path.rename(cmd_path)
        if not wait_for_file(resp_path, timeout=timeout):
            raise RuntimeError(f"Timed out waiting for response to {payload}")
        data = json.loads(resp_path.read_text(encoding="utf-8"))
        resp_path.unlink(missing_ok=True)
        return data

    def quit(self) -> None:
        """Stop the running app cleanly."""
        if self.proc is None:
            return
        try:
            self.send({"action": "quit"}, timeout=5.0)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10.0)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=5.0)
        self.proc = None
