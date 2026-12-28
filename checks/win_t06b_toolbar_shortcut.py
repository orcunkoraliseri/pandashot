"""WT06b: Compact Toolbar (Area/Screen only, excluded, mode persistence) and Ctrl+Alt+7 shortcut conflict."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t00_trial as wt00  # noqa: E402

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
VK_7 = ord("7")


def main() -> int:
    print("=== WT06b: Toolbar and Windows global shortcut verification ===")
    exe = wc.get_exe_path()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt06b_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"

        # 1. With another process holding Ctrl+Alt+7, app reports conflict and keeps running.
        with wc.hotkey_holder(tmp, VK_7, MOD_CONTROL | MOD_ALT):
            client = wc.AppClient(exe, cfg, tmp / "ctl1")
            client.start()
            try:
                st = client.send({"action": "get_state"})["state"]
                if not st.get("shortcut_conflict"):
                    raise RuntimeError(f"Expected shortcut conflict while holder active: {st}")
                print(f"Conflict detection PASS: {st['shortcut_conflict']}")
            finally:
                client.quit()

        # 2. Without holder, default Ctrl+Alt+7 registers cleanly with no conflict.
        client2 = wc.AppClient(exe, cfg, tmp / "ctl2")
        client2.start()
        try:
            st2 = client2.send({"action": "get_state"})["state"]
            if st2.get("shortcut_conflict"):
                raise RuntimeError(f"Unexpected conflict without holder: {st2['shortcut_conflict']}")
            if st2["settings"]["shortcut"] != "Ctrl+Alt+7":
                raise RuntimeError(f"Expected default shortcut Ctrl+Alt+7, got {st2['settings']['shortcut']!r}")
            print("Default shortcut Ctrl+Alt+7 registered with no conflict PASS.")

            # 3. Toolbar has exact buttons Area & Screen, excluded from Shot
            client2.send({"action": "set_last_mode", "mode": "area"})
            client2.send({"action": "open_toolbar"})
            ui = wc.wait_ui(client2, "toolbar_visible", True)
            if ui["toolbar_buttons"] != ["Area", "Screen"]:
                raise RuntimeError(f"Unexpected toolbar buttons: {ui['toolbar_buttons']}")
            if ui["toolbar_selected"] != "area":
                raise RuntimeError(f"Expected area preselected, got {ui['toolbar_selected']}")

            with wc.pattern_window(tmp):
                ref_img, ref_icc, scale = wc.capture_bitblt_reference()
                wc.verify_pattern_markers(ref_img, scale)
                shot = client2.send(
                    {"action": "take_shot", "mode": "screen", "out_dir": str(tmp / "shots"), "show_preview": False}
                )
                msg = wt00.compare_exact(Path(shot["pdf_path"]), ref_img, ref_icc, scale)
                print(f"Toolbar excluded from Shot PASS: {msg}")
        finally:
            client2.quit()

        # 4. Last mode survives restart
        client3 = wc.AppClient(exe, cfg, tmp / "ctl3")
        client3.start()
        try:
            client3.send({"action": "open_toolbar"})
            ui3 = wc.wait_ui(client3, "toolbar_visible", True)
            if ui3["toolbar_selected"] != "area":
                raise RuntimeError(f"Last mode did not survive restart: {ui3['toolbar_selected']}")
            print("Toolbar last mode persistence PASS.")
        finally:
            client3.quit()

    print("PASS: WT06b Toolbar and shortcut checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
