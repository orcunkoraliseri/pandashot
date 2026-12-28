"""WT06a: Floating Shot Button (topmost, excluded, non-activating, persists, off-screen reset, right-click turn off)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t00_trial as wt00  # noqa: E402


def main() -> int:
    print("=== WT06a: Floating Shot Button verification ===")
    exe = wc.get_exe_path()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt06a_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"
        ctl = tmp / "ctl"

        # 1. Non-activating check against an active foreground window
        with wc.titled_window(tmp, "WT06aActiveApp"):
            fg_before = wc.get_foreground_pid()
            client = wc.AppClient(exe, cfg, ctl)
            client.start()
            try:
                ui = wc.wait_ui(client, "shot_button_visible", True)
                wid = int(ui["shot_button_window_id"])
                info = wc.get_window_info(wid)
                if not (info["visible"] and info["topmost"] and info["affinity"] == 0x11):
                    raise RuntimeError(f"Shot button window invalid: {info}")
                if wc.get_foreground_pid() != fg_before:
                    raise RuntimeError("Shot Button stole focus on startup.")
                client.send({"action": "click_shot_button"})
                wc.wait_ui(client, "toolbar_visible", True)
                if wc.get_foreground_pid() != fg_before:
                    raise RuntimeError("Clicking Shot Button stole focus.")
                client.send({"action": "close_toolbar"})
                print("Non-activating startup and click PASS.")

                # 2. Shot Button visible on screen before Shot, 0 diffs in Shot
                with wc.pattern_window(tmp):
                    ref_img, ref_icc, scale = wc.capture_bitblt_reference()
                    wc.verify_pattern_markers(ref_img, scale)
                    shot = client.send(
                        {"action": "take_shot", "mode": "screen", "out_dir": str(tmp / "shots"), "show_preview": False}
                    )
                    if not shot.get("ok"):
                        raise RuntimeError(f"Shot with button visible failed: {shot}")
                    msg = wt00.compare_exact(Path(shot["pdf_path"]), ref_img, ref_icc, scale)
                    print(f"Shot Button excluded from Shot PASS: {msg}")

                # 3. Position survives restart; off-screen resets to bottom right
                client.send({"action": "move_shot_button", "x": 180.0, "y": 210.0})
                time.sleep(0.2)
            finally:
                client.quit()

            client2 = wc.AppClient(exe, cfg, tmp / "ctl2")
            client2.start()
            try:
                ui2 = wc.wait_ui(client2, "shot_button_visible", True)
                frame = ui2["shot_button_frame"]
                if abs(frame[0] - 180.0) > 4 or abs(frame[1] - 210.0) > 4:
                    raise RuntimeError(f"Button position did not survive restart: {frame}")
                print(f"Button position persistence PASS: {frame}")
            finally:
                client2.quit()

            # Write off-screen coordinates into settings.json and verify reset
            st_path = cfg / "settings.json"
            s = json.loads(st_path.read_text(encoding="utf-8"))
            s["shot_button_pos"] = [-9000.0, -9000.0]
            st_path.write_text(json.dumps(s), encoding="utf-8")

            client3 = wc.AppClient(exe, cfg, tmp / "ctl3")
            client3.start()
            try:
                ui3 = wc.wait_ui(client3, "shot_button_visible", True)
                frame3 = ui3["shot_button_frame"]
                if frame3[0] < 0 or frame3[1] < 0:
                    raise RuntimeError(f"Off-screen button did not reset: {frame3}")
                print(f"Off-screen reset PASS: {frame3}")

                # 4. Right-click -> Cancel keeps it -> Turn Off hides & survives restart -> Settings restores it
                client3.send({"action": "test_ui", "what": "right_click_button"})
                wc.wait_ui(client3, "turn_off_dialog_visible", True)
                client3.send({"action": "test_ui", "what": "turn_off_cancel"})
                wc.wait_ui(client3, "turn_off_dialog_visible", False)
                if not client3.send({"action": "get_state"})["ui"]["shot_button_visible"]:
                    raise RuntimeError("Cancel hid the Shot Button!")

                client3.send({"action": "test_ui", "what": "right_click_button"})
                wc.wait_ui(client3, "turn_off_dialog_visible", True)
                client3.send({"action": "test_ui", "what": "turn_off_confirm"})
                wc.wait_ui(client3, "shot_button_visible", False)
                print("Right-click Cancel & Turn Off PASS.")
            finally:
                client3.quit()

            client4 = wc.AppClient(exe, cfg, tmp / "ctl4")
            client4.start()
            try:
                st4 = client4.send({"action": "get_state"})
                if st4["ui"]["shot_button_visible"]:
                    raise RuntimeError("Turn Off did not survive restart!")
                client4.send({"action": "set_show_shot_button", "show": True})
                wc.wait_ui(client4, "shot_button_visible", True)
                print("Turn Off survives restart & Settings restores PASS.")
            finally:
                client4.quit()

    print("PASS: WT06a Floating Shot Button checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
