"""T06a verification: floating nonactivating Shot Button exclusion and persistence."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_client as gc  # noqa: E402
import t04_screenshot as t04  # noqa: E402


def main() -> int:
    """Run all T06a Shot Button checks."""
    print("=== T06a: Floating Shot Button verification ===")
    gc.ensure_helpers_built()
    app_path = gc.get_app_path()
    if not os.environ.get("PANDASHOT_APP", "").strip():
        env = os.environ.copy()
        env["MACOSX_DEPLOYMENT_TARGET"] = "13.0"
        subprocess.run(["cargo", "test"], cwd=gc.REPO_ROOT / "src-tauri", env=env, check=True)

    stop_timeouts = 0
    with tempfile.TemporaryDirectory(prefix="pandashot_t06a_") as tmp_name:
        tmp = Path(tmp_name)
        cfg_dir = tmp / "cfg"
        ctrl_dir = tmp / "ctrl"

        front_before = gc.get_frontmost_bundle_id()
        client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
        client.start()
        try:
            time.sleep(0.3)
            st = client.send({"action": "get_state"})
            ui = st["ui"]
            btn_wid = int(ui["shot_button_window_id"])
            if not ui["shot_button_visible"] or btn_wid <= 0:
                raise RuntimeError(f"Shot Button not visible: {ui}")
            layer = gc.get_window_layer(btn_wid, gc.BUNDLE_ID)
            if layer is None or layer < 25:
                raise RuntimeError(f"Shot Button layer expected >= 25, got {layer}")
            front_after_appear = gc.get_frontmost_bundle_id()
            if front_before and front_after_appear != front_before:
                raise RuntimeError(
                    f"Shot Button stole focus: {front_before} -> {front_after_appear}"
                )
            print(f"Shot Button raised & nonactivating PASS (wid={btn_wid}, layer={layer}).")

            # Click Shot Button and verify frontmost app unchanged.
            client.send({"action": "click_shot_button"})
            time.sleep(0.2)
            front_after_click = gc.get_frontmost_bundle_id()
            if front_before and front_after_click != front_before:
                raise RuntimeError(
                    f"Clicking Shot Button stole focus: {front_before} -> {front_after_click}"
                )
            client.send({"action": "close_toolbar"})
            print("Focus preservation after click PASS.")

            # Pattern test with low-level pattern window so Shot Button sits on top.
            ready_file = tmp / "pat_ready.json"
            pat_proc = subprocess.Popen(
                [str(gc.PATTERN_LOW_BIN), "--ready-file", str(ready_file)]
            )
            try:
                if not gc.wait_for_file(ready_file, timeout=10.0):
                    raise RuntimeError("Low pattern window did not become ready.")
                scale = float(json.loads(ready_file.read_text(encoding="utf-8"))["scale"])

                # Hide Shot Button to take clean pattern-only reference.
                client.send({"action": "set_show_shot_button", "show": False})
                time.sleep(0.25)
                ref_img, ref_icc = t04.take_ref(tmp / "ref.png", scale)

                # Show Shot Button and confirm on-screen & raised right before Shot.
                client.send({"action": "set_show_shot_button", "show": True})
                time.sleep(0.25)
                st2 = client.send({"action": "get_state"})
                btn_wid = int(st2["ui"]["shot_button_window_id"])
                layer_before = gc.get_window_layer(btn_wid, gc.BUNDLE_ID)
                if layer_before is None or layer_before < 25:
                    raise RuntimeError(f"Shot Button not raised before Shot: {layer_before}")

                shot = client.send(
                    {
                        "action": "take_shot",
                        "mode": "screen",
                        "out_dir": str(tmp / "out"),
                        "show_preview": False,
                    }
                )
                if not shot.get("ok"):
                    raise RuntimeError(f"Shot failed: {shot}")
                if shot.get("stop_timed_out"):
                    stop_timeouts += 1
                t04.audit_stop_timeout(shot, "t06a_button_excl")
                ok, msg = t04.compare_pdf_to_ref(
                    Path(shot["pdf_path"]), ref_img, ref_icc, scale
                )
                if not ok:
                    raise RuntimeError(f"Shot Button leaked into capture: {msg}")
                print(f"Shot Button exclusion PASS (layer={layer_before}): {msg}")
            finally:
                pat_proc.terminate()
                pat_proc.wait(timeout=5)

            # Position persistence across restart.
            client.send({"action": "move_shot_button", "x": 320.0, "y": 240.0})
            client.quit()

            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            st_re = client.send({"action": "get_state"})
            frame_re = st_re["ui"]["shot_button_frame"]
            if abs(frame_re[0] - 320.0) > 1.0 or abs(frame_re[1] - 240.0) > 1.0:
                raise RuntimeError(f"Saved position did not persist: {frame_re}")
            print(f"Position persistence PASS: {frame_re[:2]}")

            # Secondary click asks first; Cancel keeps the button, Turn Off hides it for good.
            client.send({"action": "test_ui", "what": "right_click_button"})
            gc.wait_ui(client, "turn_off_dialog_visible", True)
            client.send({"action": "test_ui", "what": "turn_off_cancel"})
            ui_c = gc.wait_ui(client, "turn_off_dialog_visible", False)
            if not ui_c["shot_button_visible"]:
                raise RuntimeError("Cancel hid the Shot Button.")
            client.send({"action": "test_ui", "what": "right_click_button"})
            gc.wait_ui(client, "turn_off_dialog_visible", True)
            client.send({"action": "test_ui", "what": "turn_off_confirm"})
            gc.wait_ui(client, "shot_button_visible", False)
            client.quit()
            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            if client.send({"action": "get_state"})["ui"]["shot_button_visible"]:
                raise RuntimeError("Turned-off Shot Button came back after restart.")
            client.send({"action": "set_show_shot_button", "show": True})
            gc.wait_ui(client, "shot_button_visible", True)
            print("Secondary-click turn off PASS (cancel, confirm, restart, back on).")

            # Off-screen position resets to bottom right.
            client.quit()
            cfg_file = cfg_dir / "settings.json"
            cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))
            cfg_data["shot_button_pos"] = [-5000.0, -5000.0]
            cfg_file.write_text(json.dumps(cfg_data), encoding="utf-8")

            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            st_off = client.send({"action": "get_state"})
            frame_off = st_off["ui"]["shot_button_frame"]
            if frame_off[0] < 500.0 or frame_off[1] < 0.0:
                raise RuntimeError(f"Off-screen position did not reset: {frame_off}")
            print(f"Off-screen reset PASS: {frame_off[:2]}")
        finally:
            client.quit()

    print(f"T06a stop_timeouts={stop_timeouts}")
    print("PASS: T06a automated Shot Button checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
