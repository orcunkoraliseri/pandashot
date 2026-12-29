"""WT07c: Save As formats (PNG/JPEG/TIFF exactness & DPI), format menu, error dialogs, toolbar timeout, reopen."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402

STEM = "Örnek Title 2026-12-27 19.49"


def main() -> int:
    print("=== WT07c: Save As formats and reopen verification ===")
    exe = wc.get_exe_path()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt07c_") as tmp_name:
        tmp = Path(tmp_name)
        src_png = tmp / "src.png"
        img = Image.new("RGB", (640, 400), (250, 250, 250))
        img.putdata([((x * 3) % 256, (y * 5) % 256, (x + y) % 256) for y in range(400) for x in range(640)])
        img.save(src_png)

        made = tmp / "made"
        subprocess.run(
            [str(exe), "--image", str(src_png), "--scale", "2", "--out", str(made)],
            check=True,
            capture_output=True,
        )
        pdf = tmp / f"{STEM}.pdf"
        next(made.glob("*.pdf")).rename(pdf)
        before = pdf.read_bytes()

        cfg = tmp / "cfg"
        client = wc.AppClient(exe, cfg, tmp / "ctl")
        client.start()
        try:
            ui = lambda: client.send({"action": "get_state"})["ui"]
            client.send({"action": "show_preview", "pdf_path": str(pdf)})
            wc.until("preview shown", lambda: ui()["preview_visible"])

            # 1. Native Save As dialog format dropdown updates dotted filenames cleanly
            client.send({"action": "test_ui", "what": "save_as_click"})
            wc.until("save dialog visible", lambda: ui()["save_panel_visible"])
            for idx, ext in ((1, "png"), (2, "jpeg"), (3, "tiff"), (0, "pdf")):
                client.send({"action": "test_ui", "what": f"save_as_format:{idx}"})
                wc.until(f"name for {ext}", lambda e=ext: ui()["save_panel_name"] == f"{STEM}.{e}")
            client.send({"action": "test_ui", "what": "save_as_cancel"})
            wc.until("save dialog closed", lambda: not ui()["save_panel_visible"])
            print("Save As format menu PASS.")

            # 2. Export PNG, JPEG, TIFF with exact DPI (144) and pixel checks, keeping PDF untouched
            for ext, kind in (("png", "PNG"), ("jpg", "JPEG"), ("tiff", "TIFF")):
                dest = tmp / f"{STEM}.{ext}"
                client.send({"action": "show_preview", "pdf_path": str(pdf)})
                wc.until("preview shown", lambda: ui()["preview_visible"])
                resp = client.send({"action": "preview_save_as", "dest": str(dest)})
                if not resp.get("ok"):
                    raise RuntimeError(f"{ext} export failed: {resp}")
                wc.until(f"preview closed after {ext}", lambda: not ui()["preview_visible"])
                with Image.open(dest) as got:
                    dpi = round(float(got.info["dpi"][0]))
                    if (got.format, got.size, dpi) != (kind, (640, 400), 144):
                        raise RuntimeError(f"{ext}: got {(got.format, got.size, dpi)}, exp {(kind, (640, 400), 144)}")
                    a, b = got.convert("RGB").tobytes(), img.tobytes()
                worst = max(abs(x - y) for x, y in zip(a, b))
                mean = sum(abs(x - y) for x, y in zip(a, b)) / len(b)
                if (kind != "JPEG" and worst != 0) or mean > 4.0:
                    raise RuntimeError(f"{ext}: pixels differ worst={worst}, mean={mean:.2f}")
                print(f"  {kind} PASS (worst={worst}, mean={mean:.2f}, {dpi} dpi, {dest.stat().st_size} bytes)")

            if pdf.read_bytes() != before:
                raise RuntimeError("An image copy changed or moved the PDF!")
            if json.loads((cfg / "settings.json").read_text(encoding="utf-8"))["last_save_format"] != "tiff":
                raise RuntimeError("Last save format was not remembered.")

            # Verify TIFF is preselected on next Save As
            client.send({"action": "show_preview", "pdf_path": str(pdf)})
            client.send({"action": "test_ui", "what": "save_as_click"})
            wc.until("TIFF preselected", lambda: ui()["save_panel_name"] == f"{STEM}.tiff")
            client.send({"action": "test_ui", "what": "save_as_cancel"})
            wc.until("save dialog closed", lambda: not ui()["save_panel_visible"])

            # Failed Save As keeps preview open and leaves no temp file
            bad = client.send({"action": "preview_save_as", "dest": str(tmp / "nope" / "x.png")})
            if bad.get("ok") or list(tmp.glob(".pandashot-*")):
                raise RuntimeError(f"Bad folder export unexpected result: {bad}")
            if not ui()["preview_visible"]:
                raise RuntimeError("Failed Save As closed the preview!")
            print("PDF kept, format remembered, failed Save As handled PASS.")

            # 3. Failed Delete keeps preview & shows note; failed Shot shows error dialog
            ghost = tmp / "gone.pdf"
            client.send({"action": "show_preview", "pdf_path": str(ghost)})
            client.send({"action": "test_ui", "what": "delete_click"})
            wc.until("failed delete note", lambda: ui()["preview_note"].startswith("Not deleted"))
            if not ui()["preview_visible"]:
                raise RuntimeError("Failed delete closed the preview!")

            shots = tmp / "shots"
            resp = client.send(
                {"action": "take_shot", "mode": "area", "rect": [10, 10, 0, 0], "out_dir": str(shots)}
            )
            err_text = wc.until("error dialog", lambda: ui()["error_dialog_text"])
            client.send({"action": "test_ui", "what": "error_close"})
            wc.until("error dialog closed", lambda: not ui()["error_dialog_text"])
            if resp.get("ok") or shots.exists():
                raise RuntimeError(f"Failed Shot unexpectedly succeeded: {resp}")
            print(f"Failed Delete & failed Shot dialogs PASS ({err_text!r}).")

            # 4. Typed ~ folder expansion & relative path refusal + toolbar 15s timeout
            home = client.send({"action": "set_output_folder", "path": "~/WT07c"})["state"]
            if Path(home["settings"]["output_folder"]) != Path.home() / "WT07c":
                raise RuntimeError(f"~ not expanded: {home['settings']['output_folder']}")
            if client.send({"action": "set_output_folder", "path": "WT07c"}).get("ok"):
                raise RuntimeError("Relative folder path was accepted!")

            client.send({"action": "open_toolbar"})
            wc.until("toolbar open", lambda: ui()["toolbar_visible"])
            wc.until("toolbar auto-close", lambda: not ui()["toolbar_visible"], timeout=20.0)
            print("Typed folder & toolbar 15s timeout PASS.")

            # 5. Reopening pandashot.exe while running opens Settings; closing Settings keeps app alive
            window = lambda close=False: client.send({"action": "settings_window", "close": close})["open"]
            if window():
                raise RuntimeError("Settings was already open.")
            subprocess.run([str(exe), "--config-dir", str(cfg)], check=True, timeout=15)
            wc.until("Settings opens on reopen", window, timeout=10.0)
            window(True)
            wc.until("Settings closes", lambda: not window(), timeout=10.0)
            time.sleep(1.0)
            client.send({"action": "get_state"}, timeout=5.0)
            print("Reopen shows Settings & closing Settings keeps PandaShot running PASS.")
        finally:
            client.quit()

    print("PASS: WT07c Save As formats and reopen checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
