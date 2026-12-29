"""T06b verification: toolbar items, exclusion, last mode, and shortcut conflict."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_client as gc  # noqa: E402
import t04_screenshot as t04  # noqa: E402


def main() -> int:
    """Run all T06b toolbar and shortcut checks."""
    print("=== T06b: Toolbar and shortcut verification ===")
    gc.ensure_helpers_built()
    app_path = gc.get_app_path()

    # Check README documents undetectable macOS system shortcuts.
    readme_text = (gc.REPO_ROOT / "README.md").read_text(encoding="utf-8").lower()
    if "system shortcut" not in readme_text or "cannot be detected" not in readme_text:
        raise RuntimeError("README.md missing note about undetectable system shortcuts.")
    print("README system-shortcut caveat PASS.")

    stop_timeouts = 0
    with tempfile.TemporaryDirectory(prefix="pandashot_t06b_") as tmp_name:
        tmp = Path(tmp_name)
        cfg_dir = tmp / "cfg"
        ctrl_dir = tmp / "ctrl"

        # 1. Normal start (no conflict helper).
        client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
        client.start()
        try:
            st0 = client.send({"action": "get_state"})
            if st0["state"]["shortcut_conflict"] is not None:
                raise RuntimeError(
                    f"Unexpected shortcut conflict without holder: {st0['state']}"
                )
            print("No-conflict start PASS.")

            # Open toolbar and verify exact buttons ["Area", "Screen"].
            client.send({"action": "open_toolbar"})
            time.sleep(0.2)
            st_tb = client.send({"action": "get_state"})
            btns = st_tb["ui"]["toolbar_buttons"]
            if btns != ["Area", "Screen"]:
                raise RuntimeError(f"Expected toolbar buttons ['Area', 'Screen'], got {btns}")
            tb_wid = int(st_tb["ui"]["toolbar_window_id"])
            layer = gc.get_window_layer(tb_wid, gc.BUNDLE_ID)
            if layer is None or layer < 25:
                raise RuntimeError(f"Toolbar not raised on screen: {layer}")
            print(f"Toolbar items & layer PASS: buttons={btns}, wid={tb_wid}, layer={layer}")

            # Verify toolbar excluded from Shot over low pattern window.
            ready_file = tmp / "pat_ready.json"
            pat_proc = subprocess.Popen(
                [str(gc.PATTERN_LOW_BIN), "--ready-file", str(ready_file)]
            )
            try:
                if not gc.wait_for_file(ready_file, timeout=10.0):
                    raise RuntimeError("Low pattern window did not become ready.")
                scale = float(json.loads(ready_file.read_text(encoding="utf-8"))["scale"])

                client.send({"action": "close_toolbar"})
                client.send({"action": "set_show_shot_button", "show": False})
                time.sleep(0.25)
                ref_img, ref_icc = t04.take_ref(tmp / "ref.png", scale)

                client.send({"action": "open_toolbar"})
                time.sleep(0.25)
                st_before = client.send({"action": "get_state"})
                tb_wid_now = int(st_before["ui"]["toolbar_window_id"])
                if gc.get_window_layer(tb_wid_now, gc.BUNDLE_ID) is None:
                    raise RuntimeError("Toolbar not on screen right before Shot.")

                shot = client.send(
                    {
                        "action": "take_shot",
                        "mode": "screen",
                        "out_dir": str(tmp / "out"),
                        "show_preview": False,
                    }
                )
                if not shot.get("ok"):
                    raise RuntimeError(f"Toolbar exclusion shot failed: {shot}")
                if shot.get("stop_timed_out"):
                    stop_timeouts += 1
                t04.audit_stop_timeout(shot, "t06b_toolbar_excl")
                ok, msg = t04.compare_pdf_to_ref(
                    Path(shot["pdf_path"]), ref_img, ref_icc, scale
                )
                if not ok:
                    raise RuntimeError(f"Toolbar leaked into capture: {msg}")
                print(f"Toolbar exclusion PASS (wid={tb_wid_now}): {msg}")
            finally:
                pat_proc.terminate()
                pat_proc.wait(timeout=5)

            # Last mode survives restart.
            client.send({"action": "set_last_mode", "mode": "area"})
            client.quit()

            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            client.send({"action": "open_toolbar"})
            time.sleep(0.15)
            st_re = client.send({"action": "get_state"})
            if st_re["ui"]["toolbar_selected"] != "area":
                raise RuntimeError(
                    f"last_mode did not persist: {st_re['ui']}"
                )
            print("last_mode persistence PASS ('area').")

            # A reused panel can get stuck on another desktop, so each opening needs a new one.
            first_wid = int(st_re["ui"]["toolbar_window_id"])
            client.send({"action": "close_toolbar"})
            client.send({"action": "open_toolbar"})
            time.sleep(0.25)
            second_wid = int(client.send({"action": "get_state"})["ui"]["toolbar_window_id"])
            if second_wid == first_wid:
                raise RuntimeError("The toolbar reused its old window.")
            if gc.get_window_layer(second_wid, gc.BUNDLE_ID) is None:
                raise RuntimeError("The reopened toolbar is not on screen.")
            print("Reopened toolbar PASS (new window, on screen).")
            client.quit()
        finally:
            client.quit()

        # 2. Conflict test: helper holds Cmd+Shift+7 exclusively.
        holder_ready = tmp / "holder.ready"
        holder = subprocess.Popen(
            [str(gc.HOTKEY_HOLDER_BIN), str(holder_ready), "26", str((1 << 8) | (1 << 9))]
        )
        try:
            if not gc.wait_for_file(holder_ready, timeout=6.0):
                raise RuntimeError("Hotkey holder failed to register Cmd+Shift+7.")
            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            try:
                st_conf = client.send({"action": "get_state"})
                conflict = st_conf["state"]["shortcut_conflict"]
                if not conflict:
                    raise RuntimeError("App did NOT report shortcut conflict!")
                print(f"Conflict detection PASS (app stayed running): '{conflict}'")
            finally:
                client.quit()
        finally:
            holder.terminate()
            holder.wait(timeout=5)

    print(f"T06b stop_timeouts={stop_timeouts}")
    print("PASS: T06b automated toolbar and shortcut checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
