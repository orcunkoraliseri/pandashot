"""WT12: Chrome Web Store add-on ID and real-mouse Shot Button slips.

The app starts with its own temporary APPDATA, so the owner's settings are not touched. The
Chrome registry entry is put back afterwards.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time
import winreg

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t11_fullscreen_input as wt11  # noqa: E402

HOST = "org.pandashot.desktop"
KEY = rf"Software\Google\Chrome\NativeMessagingHosts\{HOST}"
STORE_ID = "ielfefcfefnjceipiopmmdcjhgajocmp"
OWN_ID = "amkejpppjkfgjpabhjfagbbkedakmofo"


def read_key() -> str | None:
    try:
        return winreg.QueryValue(winreg.HKEY_CURRENT_USER, KEY)
    except OSError:
        return None


def restore_key(old: str | None) -> None:
    if old is not None:
        winreg.SetValue(winreg.HKEY_CURRENT_USER, KEY, winreg.REG_SZ, old)
    elif read_key() is not None:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)


def say_hello(exe: Path, ext_id: str, cfg: Path) -> dict:
    body = json.dumps({"type": "hello"}).encode()
    run = subprocess.run(
        [str(exe), f"chrome-extension://{ext_id}/", "--parent-window=0"],
        input=struct.pack("<I", len(body)) + body,
        capture_output=True,
        env={**os.environ, "PANDASHOT_PAGE_CONFIG_DIR": str(cfg)},
        timeout=15,
    )
    if run.returncode != 0 or len(run.stdout) < 4:
        raise RuntimeError(f"{ext_id}: rc={run.returncode} {run.stdout!r} {run.stderr!r}")
    size = struct.unpack("<I", run.stdout[:4])[0]
    return json.loads(run.stdout[4 : 4 + size])


def check_ids(exe: Path, tmp: Path) -> None:
    for ext_id in (OWN_ID, STORE_ID):
        reply = say_hello(exe, ext_id, tmp / "page_cfg")
        if reply != {"ok": True}:
            raise RuntimeError(f"Wrong hello answer for {ext_id}: {reply}")
        print(f"hello from {ext_id} PASS: {reply}")

    old_key = read_key()
    appdata = tmp / "appdata"
    appdata.mkdir()
    ctl = tmp / "ctl_reg"
    ctl.mkdir()
    # No --config-dir: only a normal start tells Chrome where the app is.
    proc = subprocess.Popen(
        [str(exe), "--test-control-dir", str(ctl)], env={**os.environ, "APPDATA": str(appdata)}
    )
    client = wc.AppClient(exe, appdata, ctl)
    client.proc = proc
    try:
        manifest = appdata / HOST / f"{HOST}.json"
        if not wc.wait_for_file(manifest, timeout=20):
            raise RuntimeError(f"App did not write {manifest}")
        data = wc.read_json_retry(manifest)
        want = {f"chrome-extension://{i}/" for i in (OWN_ID, STORE_ID)}
        if set(data["allowed_origins"]) != want or Path(data["path"]) != exe:
            raise RuntimeError(f"Wrong Chrome file: {data}")
        wc.until("registry entry", lambda: read_key() == str(manifest))
        print("Normal start writes both IDs and its own path in the Chrome file PASS.")
        time.sleep(1.0)
    finally:
        client.quit()
        restore_key(old_key)
    if read_key() != old_key:
        raise RuntimeError("Chrome registry entry was not put back")


def move(x: int, y: int) -> None:
    """Move like a real mouse. After SetCursorPos the app hears of each step one step late."""
    w, h, _ = wc.get_primary_monitor_metrics()
    wt11.user32.mouse_event(0x8001, (x * 65536 + w - 1) // w, (y * 65536 + h - 1) // h, 0, 0)
    time.sleep(0.04)


def slip(start: tuple[int, int], dx: int, dy: int) -> None:
    move(*start)
    wt11.user32.mouse_event(2, 0, 0, 0, 0)
    for i in range(1, 5):
        move(start[0] + dx * i // 4, start[1] + dy * i // 4)
    time.sleep(0.3)  # a busy computer may hear of the last step late
    wt11.user32.mouse_event(4, 0, 0, 0, 0)


def check_slips(exe: Path, tmp: Path) -> None:
    _, _, scale = wc.get_primary_monitor_metrics()
    app = wc.AppClient(exe, tmp / "cfg", tmp / "ctl")
    app.start()
    try:
        app.send({"action": "move_shot_button", "x": 600.0, "y": 500.0})
        time.sleep(0.4)
        btn = wc.until("Shot Button", lambda: wt11.visible("PandaShotButtonClass"))
        toolbar = lambda: wt11.visible("PandaShotToolbarClass")  # noqa: E731
        near, far = round(11 * scale), round(15 * scale)
        for dx, dy in ((0, 0), (4, 0), (-6, 5), (near, 0), (0, -near)):
            before = wt11.rect(btn)
            slip(wt11.middle(before), dx, dy)
            wc.until(f"slip {dx},{dy} opens the menu", toolbar)
            if wt11.rect(btn) != before:
                raise RuntimeError(f"Slip {dx},{dy} moved the button")
            app.send({"action": "close_toolbar"})
            wc.until("menu closed", lambda: not toolbar())
        print(f"Clicks slipping 0 to {near} px at {scale:.0%} open the menu PASS.")
        for dx, dy in ((far, 0), (-150, 90)):
            before = wt11.rect(btn)
            slip(wt11.middle(before), dx, dy)
            time.sleep(0.6)
            after = wt11.rect(btn)
            if toolbar() or (after[0] - before[0], after[1] - before[1]) != (dx, dy):
                raise RuntimeError(f"Drag {dx},{dy}: {before} -> {after}, menu={bool(toolbar())}")
        print("Longer moves drag the button exactly and open no menu PASS.")
    finally:
        app.quit()


def main() -> int:
    print("=== WT12: store add-on ID and Shot Button slips ===")
    exe = wc.get_exe_path().resolve()
    source = (wc.REPO_ROOT / "src-tauri/src/page_host.rs").read_text(encoding="utf-8")
    if set(re.findall(r'EXTENSION_ID: &str = "(\w+)"', source)) != {OWN_ID, STORE_ID}:
        raise RuntimeError("The add-on IDs in page_host.rs and in this check differ")
    with tempfile.TemporaryDirectory(prefix="pandashot_wt12_", ignore_cleanup_errors=True) as name:
        check_ids(exe, Path(name).resolve())
        check_slips(exe, Path(name))
    print("PASS: WT12 store add-on ID and slip checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
