"""Shared emulator & UI-layout helpers for PandaShot Android automated checks (API 29–35)."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import subprocess
import time

PACKAGE_NAME = "org.pandashot.android"


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return its completed process."""
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check, timeout=timeout)


def find_sdk_tools() -> tuple[Path, Path, Path, Path, Path, Path]:
    """Return `(sdk, adb, aapt2, apksigner, readelf, android_cli)`."""
    sdk = Path(os.environ.get("ANDROID_HOME") or (Path.home() / "Library/Android/sdk"))
    adb = sdk / "platform-tools" / "adb"
    bt_dir = sorted((sdk / "build-tools").glob("*"))[-1]
    aapt2 = bt_dir / "aapt2"
    apksigner = bt_dir / "apksigner"
    ndk_dir = sorted((sdk / "ndk").glob("*"))[-1]
    readelf = ndk_dir / "toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf"
    android_cli = Path.home() / ".local/bin/android"
    return sdk, adb, aapt2, apksigner, readelf, android_cli


def get_serial(adb: Path) -> str:
    """Return ANDROID_SERIAL if set and online, otherwise the first online device."""
    out = run_cmd([str(adb), "devices"]).stdout
    online: list[str] = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            online.append(parts[0])
    wanted = os.environ.get("ANDROID_SERIAL", "").strip()
    if wanted:
        if wanted in online:
            return wanted
        raise RuntimeError(f"ANDROID_SERIAL={wanted!r} is not online; devices={online}")
    if online:
        return online[0]
    raise RuntimeError(f"No online Android emulator/device:\n{out}")


def adb_cmd(
    adb: Path,
    serial: str,
    *args: str,
    check: bool = True,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    """Execute an adb subcommand against a specific emulator/device serial."""
    return run_cmd([str(adb), "-s", serial, *args], check=check, timeout=timeout)


def get_sdk_int(adb: Path, serial: str) -> int:
    """Return the Android API level (`ro.build.version.sdk`) of the connected device."""
    raw = adb_cmd(adb, serial, "shell", "getprop", "ro.build.version.sdk").stdout.strip()
    return int(raw)


def scan_media_path(adb: Path, serial: str, remote_path: str) -> None:
    """Trigger MediaStore indexing across API 29–35."""
    adb_cmd(
        adb,
        serial,
        "shell",
        "content",
        "call",
        "--uri",
        "content://media",
        "--method",
        "scan_file",
        "--arg",
        remote_path,
        check=False,
    )
    adb_cmd(
        adb,
        serial,
        "shell",
        "am",
        "broadcast",
        "-a",
        "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
        "-d",
        f"file://{remote_path}",
        check=False,
    )


def get_pandashot_dir(adb: Path, serial: str) -> str:
    """Return the default PandaShot folder (`/sdcard/Documents/PandaShot` on API 30+, `/sdcard/Download/PandaShot` on API 29)."""
    return "/sdcard/Documents/PandaShot" if get_sdk_int(adb, serial) >= 30 else "/sdcard/Download/PandaShot"


def clean_pandashot_dir(adb: Path, serial: str, picture_glob: str | None = None) -> None:
    """Remove all files (including hidden `.trashed-*`) from the default PandaShot folder and re-scan."""
    sdk_int = get_sdk_int(adb, serial)
    target_dir = "/sdcard/Documents/PandaShot" if sdk_int >= 30 else "/sdcard/Download/PandaShot"
    emulated_dir = (
        "/storage/emulated/0/Documents/PandaShot"
        if sdk_int >= 30
        else "/storage/emulated/0/Download/PandaShot"
    )
    adb_cmd(
        adb,
        serial,
        "shell",
        f"rm -rf {target_dir} && mkdir -p {target_dir}",
        check=False,
    )
    if sdk_int < 30:
        adb_cmd(
            adb,
            serial,
            "shell",
            "rm -rf /sdcard/Documents/PandaShot",
            check=False,
        )
        adb_cmd(
            adb,
            serial,
            "shell",
            "content delete --uri content://media/external/file "
            "--where \"_data LIKE '/storage/emulated/0/Download/PandaShot/%' "
            "OR _data LIKE '/storage/emulated/0/Documents/PandaShot/%'\"",
            check=False,
        )
        adb_cmd(
            adb,
            serial,
            "shell",
            "content",
            "delete",
            "--uri",
            "content://media/external/downloads",
            "--where",
            "relative_path LIKE 'Download/PandaShot%'",
            check=False,
        )
    if picture_glob:
        adb_cmd(adb, serial, "shell", f"rm -rf {picture_glob}", check=False)
    scan_media_path(adb, serial, emulated_dir)


def push_and_get_uri(
    adb: Path,
    serial: str,
    local_file: Path,
    remote_name: str,
    *,
    is_image: bool = True,
) -> str:
    """Push a local fixture to Pictures/ and wait for its MediaStore content URI."""
    remote_path = f"/storage/emulated/0/Pictures/{remote_name}"
    adb_cmd(adb, serial, "push", str(local_file), remote_path)
    scan_media_path(adb, serial, remote_path)
    if not is_image:
        return f"file://{remote_path}"
    pat = re.compile(rf"_id=(\d+),\s*_display_name={re.escape(remote_name)}(?:,|$)")
    deadline = time.time() + 20.0
    while time.time() < deadline:
        q = adb_cmd(
            adb,
            serial,
            "shell",
            "content",
            "query",
            "--uri",
            "content://media/external/images/media",
            "--projection",
            "_id:_display_name",
            check=False,
        ).stdout
        for line in q.splitlines():
            m = pat.search(line)
            if m:
                return f"content://media/external/images/media/{m.group(1)}"
        time.sleep(0.4)
    raise RuntimeError(f"MediaStore did not index {remote_path}")


def list_pandashot_pdfs(adb: Path, serial: str) -> set[str]:
    """List visible `.pdf` files in the default PandaShot folder (excluding `.trashed-*`)."""
    target_dir = get_pandashot_dir(adb, serial)
    out = adb_cmd(adb, serial, "shell", "ls", "-1", target_dir, check=False).stdout
    return {
        line.strip()
        for line in out.splitlines()
        if line.strip().endswith(".pdf") and not line.strip().startswith(".")
    }


def list_trashed_pdfs(adb: Path, serial: str) -> list[str]:
    """List hidden `.trashed-*.pdf` files in the default PandaShot folder."""
    target_dir = get_pandashot_dir(adb, serial)
    out = adb_cmd(adb, serial, "shell", "ls", "-1a", target_dir, check=False).stdout
    return [
        line.strip()
        for line in out.splitlines()
        if line.strip().startswith(".trashed-") and line.strip().endswith(".pdf")
    ]


def get_layout_windows(android_cli: Path, serial: str) -> list[dict]:
    """Return parsed JSON window list from `android layout --flat`, retrying transient empty outputs."""
    last_err: Exception | None = None
    for attempt in range(5):
        res = run_cmd(
            [str(android_cli), "--no-metrics", "layout", "--device", serial, "--flat"],
            check=False,
        )
        raw = res.stdout.strip()
        if res.returncode == 0 and raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return parsed
                last_err = RuntimeError(f"Expected list from android layout --flat, got {type(parsed)}")
            except json.JSONDecodeError as exc:
                last_err = exc
        else:
            last_err = RuntimeError(
                f"android layout --flat returned rc={res.returncode}, stdout={raw[:120]!r}, stderr={res.stderr[:200]!r}"
            )
        if attempt < 4:
            time.sleep(0.8)
    raise RuntimeError(f"get_layout_windows failed after retries: {last_err}")


def parse_bounds(bounds_str: str) -> tuple[int, int, int, int] | None:
    """Parse `'[left,top][right,bottom]'` into `(left, top, right, bottom)`."""
    m = re.match(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", bounds_str.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))


def parse_center(center_str: str) -> tuple[int, int] | None:
    """Parse `'[x,y]'` into `(x, y)`."""
    m = re.match(r"\[(-?\d+),(-?\d+)\]", center_str.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def get_app_nodes(windows: list[dict], package: str = PACKAGE_NAME) -> list[dict]:
    """Collect all content nodes belonging to `package` across active layout windows."""
    nodes: list[dict] = []
    for w in windows:
        if w.get("package") == package:
            content = w.get("content", [])
            if isinstance(content, list):
                nodes.extend(n for n in content if isinstance(n, dict))
    return nodes


def find_node_center(
    windows: list[dict],
    package: str = PACKAGE_NAME,
    *,
    text: str | None = None,
    text_contains: str | None = None,
    desc: str | None = None,
) -> tuple[int, int] | None:
    """Find the `(x, y)` center of a UI node by exact text, substring, or content-desc."""
    for node in get_app_nodes(windows, package):
        ntext = str(node.get("text") or "")
        ndesc = str(node.get("content-desc") or "")
        matched = False
        if text is not None and ntext == text:
            matched = True
        elif text_contains is not None and text_contains in ntext:
            matched = True
        elif desc is not None and ndesc == desc:
            matched = True
        if matched:
            c = parse_center(str(node.get("center") or ""))
            if c is not None:
                return c
            b = parse_bounds(str(node.get("bounds") or ""))
            if b is not None:
                return (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
    return None


def assert_app_layout_bounds(
    windows: list[dict],
    expected_labels: list[str],
    *,
    package: str = PACKAGE_NAME,
    screen_w: int = 1080,
) -> int:
    """Assert expected labels exist and zero app nodes clip past `[0, screen_w]`."""
    nodes = get_app_nodes(windows, package)
    if not nodes:
        raise RuntimeError(
            f"No layout nodes found for package {package}; active packages="
            f"{[w.get('package') for w in windows]}"
        )
    all_text = "\n".join(
        f"{n.get('text') or ''} {n.get('content-desc') or ''}" for n in nodes
    )
    for label in expected_labels:
        if label not in all_text:
            raise RuntimeError(
                f"Expected label {label!r} not found in {package} layout:\n{all_text[:1000]}"
            )
    checked = 0
    for n in nodes:
        b_raw = n.get("bounds")
        if not isinstance(b_raw, str):
            continue
        b = parse_bounds(b_raw)
        if b is None:
            continue
        left, _, right, _ = b
        checked += 1
        if left < -2 or right > screen_w + 2:
            raise RuntimeError(
                f"UI element clipped outside [0, {screen_w}]: bounds={b_raw}, node={n}"
            )
    if checked == 0:
        raise RuntimeError(f"Layout bounds check parsed 0 bounds out of {len(nodes)} nodes!")
    return checked


def clear_debug_result(adb: Path, serial: str, run_id: str) -> None:
    """Remove a previous `DebugTestActivity` JSON result from internal `filesDir` via `run-as`."""
    adb_cmd(
        adb,
        serial,
        "shell",
        "run-as",
        PACKAGE_NAME,
        "rm",
        "-f",
        f"files/test_result_{run_id}.json",
        check=False,
    )


def pull_debug_file(adb: Path, serial: str, rel_name: str, local_dest: Path) -> None:
    """Pull a binary-safe file from internal `filesDir` via `adb exec-out run-as`."""
    res = subprocess.run(
        [str(adb), "-s", serial, "exec-out", "run-as", PACKAGE_NAME, "cat", f"files/{rel_name}"],
        check=True,
        capture_output=True,
        timeout=60,
    )
    local_dest.write_bytes(res.stdout)


def push_debug_file(adb: Path, serial: str, local_src: Path, rel_name: str) -> None:
    """Push a file byte-exactly into internal `filesDir` via stdin over `run-as`."""
    subprocess.run(
        [str(adb), "-s", serial, "shell", f"run-as {PACKAGE_NAME} sh -c 'cat > files/{rel_name}'"],
        input=local_src.read_bytes(),
        check=True,
        capture_output=True,
        timeout=60,
    )


def wait_for_debug_result(
    adb: Path,
    serial: str,
    run_id: str,
    out_dir: Path,
    timeout_s: float = 60.0,
) -> dict[str, object]:
    """Poll for `DebugTestActivity`'s JSON result file in internal `filesDir` via `run-as`."""
    rel = f"test_result_{run_id}.json"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        chk = adb_cmd(
            adb,
            serial,
            "shell",
            "run-as",
            PACKAGE_NAME,
            "ls",
            f"files/{rel}",
            check=False,
        )
        if chk.returncode == 0:
            local = out_dir / rel
            pull_debug_file(adb, serial, rel, local)
            return json.loads(local.read_text(encoding="utf-8"))
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for files/{rel} via run-as")


def set_airplane_mode(adb: Path, serial: str, enabled: bool) -> None:
    """Enable or disable Airplane Mode + Wi-Fi + mobile data across API 29–35."""
    state = "enable" if enabled else "disable"
    bit = "1" if enabled else "0"
    tf = "true" if enabled else "false"
    adb_cmd(adb, serial, "shell", "cmd", "connectivity", "airplane-mode", state, check=False)
    adb_cmd(adb, serial, "shell", "settings", "put", "global", "airplane_mode_on", bit, check=False)
    adb_cmd(
        adb,
        serial,
        "shell",
        "am",
        "broadcast",
        "-a",
        "android.intent.action.AIRPLANE_MODE",
        "--ez",
        "state",
        tf,
        check=False,
    )
    wifi_state = "disable" if enabled else "enable"
    adb_cmd(adb, serial, "shell", "svc", "wifi", wifi_state, check=False)
    adb_cmd(adb, serial, "shell", "svc", "data", wifi_state, check=False)
