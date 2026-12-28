"""WT07b: Settings persistence, damaged settings fallback, unsaved/ recovery, and taken shortcut refusal."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
VK_8 = ord("8")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    print("=== WT07b: Settings and unsaved folder recovery verification ===")
    exe = wc.get_exe_path()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt07b_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"
        cfg.mkdir()

        # 1. Damaged settings.json falls back to defaults with a warning.
        (cfg / "settings.json").write_text("{ broken json", encoding="utf-8")
        client = wc.AppClient(exe, cfg, tmp / "ctl1")
        client.start()
        try:
            st = client.send({"action": "get_state"})["state"]
            if not st.get("settings_warning"):
                raise RuntimeError("Damaged settings produced no warning!")
            if st["settings"]["shortcut"] != "Ctrl+Alt+7" or not st["settings"]["show_shot_button"]:
                raise RuntimeError(f"Defaults not restored: {st['settings']}")
            print("Damaged settings fallback PASS.")

            # 2. Change folder, shortcut, and hide Shot Button -> immediate effect & survives restart.
            custom_dir = tmp / "custom_shots"
            r_dir = client.send({"action": "set_output_folder", "path": str(custom_dir)})
            if not r_dir.get("ok"):
                raise RuntimeError(f"set_output_folder failed: {r_dir}")
            r_sc = client.send({"action": "set_shortcut", "shortcut": "Ctrl+Alt+9"})
            if not r_sc.get("ok"):
                raise RuntimeError(f"set_shortcut failed: {r_sc}")
            r_btn = client.send({"action": "set_show_shot_button", "show": False})
            if not r_btn.get("ok"):
                raise RuntimeError(f"set_show_shot_button failed: {r_btn}")
            wc.wait_ui(client, "shot_button_visible", False)

            # 3. Shortcut held by another process is refused while old shortcut stays active.
            with wc.hotkey_holder(tmp, VK_8, MOD_CONTROL | MOD_SHIFT):
                bad = client.send({"action": "set_shortcut", "shortcut": "Ctrl+Shift+8"})
                if bad.get("ok"):
                    raise RuntimeError("Taken shortcut was accepted!")
                st_after = client.send({"action": "get_state"})["state"]
                if st_after["settings"]["shortcut"] != "Ctrl+Alt+9":
                    raise RuntimeError(f"Old shortcut was overwritten: {st_after['settings']}")
            print("Taken shortcut refusal PASS.")
        finally:
            client.quit()

        # Verify settings survived restart
        client2 = wc.AppClient(exe, cfg, tmp / "ctl2")
        client2.start()
        try:
            st2 = client2.send({"action": "get_state"})["state"]
            if (
                st2["settings"]["output_folder"] != str(custom_dir)
                or st2["settings"]["shortcut"] != "Ctrl+Alt+9"
                or st2["settings"]["show_shot_button"] is not False
            ):
                raise RuntimeError(f"Settings did not survive restart: {st2['settings']}")
            print("Settings persistence across restart PASS.")

            # 4. Unwritable folder -> lands in unsaved/, dismiss keeps file, recovery moves without overwrite
            with wc.unwritable_dir(tmp / "locked_dir") as locked:
                shot = client2.send(
                    {"action": "take_shot", "mode": "screen", "out_dir": str(locked), "show_preview": False}
                )
                if not (shot.get("ok") and shot.get("saved_to_unsaved")):
                    raise RuntimeError(f"Unwritable shot did not fall back to unsaved/: {shot}")
                unsaved_pdf = Path(shot["pdf_path"])
                orig_hash = sha256(unsaved_pdf)

            # Dismiss banner must NOT delete the file
            d = client2.send({"action": "dismiss_unsaved"})
            if d["state"]["unsaved_banner_visible"]:
                raise RuntimeError("Banner did not dismiss")
            if not unsaved_pdf.is_file() or sha256(unsaved_pdf) != orig_hash:
                raise RuntimeError("Dismiss deleted or altered unsaved PDF!")

            # Pre-create a colliding file in destination to verify no overwrite
            rec_dir = tmp / "recovered"
            rec_dir.mkdir()
            colliding = rec_dir / unsaved_pdf.name
            colliding.write_bytes(b"existing-precious-file")
            col_hash = sha256(colliding)

            mv = client2.send({"action": "move_unsaved", "folder": str(rec_dir)})
            if not mv.get("ok") or len(mv.get("moved", [])) != 1:
                raise RuntimeError(f"move_unsaved failed: {mv}")
            moved_path = Path(mv["moved"][0])
            if sha256(moved_path) != orig_hash:
                raise RuntimeError("Recovered PDF hash changed!")
            if sha256(colliding) != col_hash:
                raise RuntimeError("Recovery overwrote an existing file!")
            if unsaved_pdf.exists():
                raise RuntimeError("Source PDF still left in unsaved/ after recovery!")
            print(f"Unsaved recovery (dismiss-safe & no-overwrite) PASS: {moved_path.name}")
        finally:
            client2.quit()

    print("PASS: WT07b Settings and recovery checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
