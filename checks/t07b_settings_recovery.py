"""T07b verification: settings persistence, damaged file, shortcut conflict, unsaved/."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_client as gc  # noqa: E402
import t04_screenshot as t04  # noqa: E402


def sha256_file(path: Path) -> str:
    """Return lowercase SHA-256 hex digest of path."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    """Run all T07b settings and folder recovery checks."""
    print("=== T07b: Settings and folder recovery verification ===")
    gc.ensure_helpers_built()
    app_path = gc.get_app_path()
    stop_timeouts = 0

    with tempfile.TemporaryDirectory(prefix="pandashot_t07b_") as tmp_name:
        tmp = Path(tmp_name)
        cfg_dir = tmp / "cfg"
        ctrl_dir = tmp / "ctrl"
        custom_folder = tmp / "CustomOut"
        cfg_dir.mkdir(parents=True)

        # 1. Damaged settings file -> falls back to defaults with warning.
        (cfg_dir / "settings.json").write_text("{ broken json", encoding="utf-8")
        client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
        client.start()
        try:
            st_dmg = client.send({"action": "get_state"})
            if not st_dmg["state"]["settings_warning"]:
                raise RuntimeError("Damaged settings.json produced no warning!")
            if st_dmg["state"]["settings"]["shortcut"] != "Cmd+Shift+7":
                raise RuntimeError("Damaged settings did not restore default shortcut!")
            print(f"Damaged settings fallback PASS: '{st_dmg['state']['settings_warning']}'")

            # 2. Change folder, shortcut, and hide Shot Button -> immediate effect & persist.
            client.send({"action": "set_output_folder", "path": str(custom_folder)})
            client.send({"action": "set_show_shot_button", "show": False})
            sc_resp = client.send({"action": "set_shortcut", "shortcut": "Cmd+Shift+8"})
            if not sc_resp.get("ok"):
                raise RuntimeError(f"Setting Cmd+Shift+8 failed: {sc_resp}")
            time.sleep(0.2)
            st_imm = client.send({"action": "get_state"})
            if st_imm["ui"]["shot_button_visible"]:
                raise RuntimeError("Hiding Shot Button did not take immediate effect!")
            client.quit()

            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            st_re = client.send({"action": "get_state"})
            s = st_re["state"]["settings"]
            if (
                s["output_folder"] != str(custom_folder)
                or s["shortcut"] != "Cmd+Shift+8"
                or s["show_shot_button"] is not False
            ):
                raise RuntimeError(f"Settings did not survive restart: {s}")
            print("Settings immediate effect & restart persistence PASS.")

            # 3. Taken shortcut refused, old shortcut kept working.
            holder_ready = tmp / "holder9.ready"
            holder = subprocess.Popen(
                [str(gc.HOTKEY_HOLDER_BIN), str(holder_ready), "25", str((1 << 8) | (1 << 9))]
            )  # Cmd+Shift+9
            try:
                if not gc.wait_for_file(holder_ready, timeout=6.0):
                    raise RuntimeError("Hotkey holder failed to hold Cmd+Shift+9.")
                bad_sc = client.send({"action": "set_shortcut", "shortcut": "Cmd+Shift+9"})
                if bad_sc.get("ok"):
                    raise RuntimeError("Taken shortcut Cmd+Shift+9 was accepted!")
                if bad_sc["state"]["settings"]["shortcut"] != "Cmd+Shift+8":
                    raise RuntimeError("Old shortcut Cmd+Shift+8 was overwritten!")
                print(f"Taken shortcut refused PASS: '{bad_sc['error']}' (kept Cmd+Shift+8)")
            finally:
                holder.terminate()
                holder.wait(timeout=5)

            # 4. Unwritable folder -> saved in unsaved/, dismiss keeps it, restart
            # offers it again, Choose Folder moves without overwriting.
            ro_dir = tmp / "readonly_out"
            ro_dir.mkdir()
            ro_dir.chmod(0o555)
            try:
                shot = client.send(
                    {
                        "action": "take_shot",
                        "mode": "screen",
                        "out_dir": str(ro_dir),
                        "title": "RecoverMe",
                        "show_preview": False,
                    }
                )
            finally:
                ro_dir.chmod(0o755)
            if not shot.get("ok") or not shot.get("saved_to_unsaved"):
                raise RuntimeError(f"Expected unsaved fallback: {shot}")
            if shot.get("stop_timed_out"):
                stop_timeouts += 1
            t04.audit_stop_timeout(shot, "t07b_unsaved")
            unsaved_pdf = Path(shot["pdf_path"])
            orig_hash = sha256_file(unsaved_pdf)

            # Dismiss banner -> file stays untouched.
            client.send({"action": "dismiss_unsaved"})
            if not unsaved_pdf.is_file() or sha256_file(unsaved_pdf) != orig_hash:
                raise RuntimeError("Dismissing unsaved banner altered/deleted the PDF!")
            client.quit()

            # Restart -> unsaved PDF offered again.
            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            st_rec = client.send({"action": "get_state"})
            if not st_rec["state"]["unsaved_banner_visible"]:
                raise RuntimeError("Unsaved banner did not reappear after restart!")
            if str(unsaved_pdf) not in st_rec["state"]["unsaved_pdfs"]:
                raise RuntimeError("Unsaved PDF missing after restart!")

            # Place colliding file in destination to verify move never overwrites.
            dest_dir = tmp / "RecoveredDest"
            dest_dir.mkdir()
            existing = dest_dir / unsaved_pdf.name
            existing.write_bytes(b"existing-file-must-survive")
            existing_hash = sha256_file(existing)

            mv = client.send({"action": "move_unsaved", "folder": str(dest_dir)})
            if not mv.get("ok") or not mv.get("moved"):
                raise RuntimeError(f"Move unsaved failed: {mv}")
            moved_path = Path(mv["moved"][0])
            if unsaved_pdf.exists():
                raise RuntimeError("Original unsaved PDF still present after move!")
            if sha256_file(moved_path) != orig_hash:
                raise RuntimeError("Moved PDF hash changed!")
            if sha256_file(existing) != existing_hash:
                raise RuntimeError("Move overwrote existing file in destination!")
            print(f"Folder recovery PASS: moved safely to {moved_path.name} (0 overwrites).")
        finally:
            client.quit()

    print(f"T07b stop_timeouts={stop_timeouts}")
    print("PASS: T07b automated settings and folder recovery checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
