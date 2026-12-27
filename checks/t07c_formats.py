"""T07c: Save As formats, opening PandaShot again, and closing Settings. Takes no screen capture."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_client as gc

APP = Path(
    os.environ.get("PANDASHOT_APP", "").strip()
    or gc.__file__.replace(
        "checks/gui_client.py",
        "src-tauri/target/universal-apple-darwin/release/bundle/macos/PandaShot.app",
    )
)
STEM = "Örnek Title 2026-12-26 19.49"


def until(label, test, timeout=8.0):
    """Wait until `test()` is truthy and return its value."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = test()
        if value:
            return value
        time.sleep(0.1)
    raise RuntimeError(f"Timed out: {label}")


def main() -> None:
    """Run every T07c check against APP."""
    if subprocess.run(["pgrep", "-x", "pandashot"], capture_output=True).returncode == 0:
        raise RuntimeError("Quit PandaShot first: opening it again must reach the test copy.")
    with tempfile.TemporaryDirectory(prefix="pandashot_t07c_") as name:
        tmp = Path(name)
        src_png = tmp / "src.png"
        img = Image.new("RGB", (640, 400), (250, 250, 250))
        img.putdata([((x * 3) % 256, (y * 5) % 256, (x + y) % 256) for y in range(400) for x in range(640)])
        img.save(src_png)
        made = tmp / "made"
        subprocess.run(
            [str(APP / "Contents/MacOS/pandashot"), "--image", str(src_png), "--scale", "2", "--out", str(made)],
            check=True, capture_output=True,
        )
        pdf = tmp / f"{STEM}.pdf"
        next(made.glob("*.pdf")).rename(pdf)
        before = pdf.read_bytes()

        cfg = tmp / "cfg"
        client = gc.AppClient(APP, cfg, tmp / "ctl")
        client.start()
        try:
            ui = lambda: client.send({"action": "get_state"})["ui"]
            client.send({"action": "show_preview", "pdf_path": str(pdf)})

            # The dialog's format menu changes the extension, also after a dotted name.
            client.send({"action": "test_ui", "what": "save_as_click"})
            until("save dialog", lambda: ui()["save_panel_visible"])
            for index, ext in ((1, "png"), (2, "jpeg"), (3, "tiff"), (0, "pdf")):
                client.send({"action": "test_ui", "what": f"save_as_format:{index}"})
                try:
                    until(f"name for {ext}", lambda: ui()["save_panel_name"] == f"{STEM}.{ext}")
                except RuntimeError as err:
                    # The dialog takes keyboard focus: typing during the check lands in the name.
                    raise RuntimeError(f"{err}; the dialog shows {ui()['save_panel_name']!r}") from err
            client.send({"action": "test_ui", "what": "save_as_cancel"})
            until("dialog closed", lambda: not ui()["save_panel_visible"])
            print("Format menu PASS")

            for ext, kind in (("png", "PNG"), ("jpg", "JPEG"), ("tiff", "TIFF")):
                dest = tmp / f"{STEM}.{ext}"
                client.send({"action": "show_preview", "pdf_path": str(pdf)})
                until("preview shown", lambda: ui()["preview_visible"])
                resp = client.send({"action": "preview_save_as", "dest": str(dest)})
                if not resp.get("ok"):
                    raise RuntimeError(f"{ext}: {resp}")
                until(f"preview closed after saving {ext}", lambda: not ui()["preview_visible"])
                with Image.open(dest) as got:
                    dpi = round(float(got.info["dpi"][0]))
                    if (got.format, got.size, dpi) != (kind, (640, 400), 144):
                        raise RuntimeError(f"{ext}: {got.format} {got.size} {dpi} dpi")
                    a, b = got.convert("RGB").tobytes(), img.tobytes()
                worst = max(abs(x - y) for x, y in zip(a, b))
                mean = sum(abs(x - y) for x, y in zip(a, b)) / len(b)
                if (kind != "JPEG" and worst) or mean > 4:
                    raise RuntimeError(f"{ext}: pixels differ, worst {worst}, mean {mean:.2f}")
                print(f"{kind} PASS (worst difference {worst}, mean {mean:.2f}, {dpi} dpi, {dest.stat().st_size} bytes)")
            if pdf.read_bytes() != before:
                raise RuntimeError("An image copy changed or moved the PDF.")
            if json.loads((cfg / "settings.json").read_text())["last_save_format"] != "tiff":
                raise RuntimeError("The last format was not remembered.")
            client.send({"action": "show_preview", "pdf_path": str(pdf)})
            client.send({"action": "test_ui", "what": "save_as_click"})
            until("TIFF preselected", lambda: ui()["save_panel_name"] == f"{STEM}.tiff")
            client.send({"action": "test_ui", "what": "save_as_cancel"})
            bad = client.send({"action": "preview_save_as", "dest": str(tmp / "nope" / "x.png")})
            if bad.get("ok") or list(tmp.glob(".pandashot-*")):
                raise RuntimeError(f"Bad folder: {bad}")
            if not ui()["preview_visible"]:
                raise RuntimeError("A failed Save As closed the preview.")
            print("PDF kept, format remembered, error reported PASS")

            # A failed delete keeps the preview and says so.
            ghost = tmp / "gone.pdf"
            client.send({"action": "show_preview", "pdf_path": str(ghost)})
            client.send({"action": "test_ui", "what": "delete_click"})
            until("failed delete reported", lambda: ui()["preview_note"].startswith("Not deleted"))
            if not ui()["preview_visible"]:
                raise RuntimeError("The preview closed although nothing was deleted.")
            # A failed Shot opens a dialog (an empty area always fails, and saves nothing).
            shots = tmp / "shots"
            resp = client.send(
                {"action": "take_shot", "mode": "area", "rect": [10, 10, 0, 0], "out_dir": str(shots)}
            )
            text = until("error dialog", lambda: ui()["error_dialog_text"])
            client.send({"action": "test_ui", "what": "error_close"})
            until("error dialog closed", lambda: not ui()["error_dialog_text"])
            if resp.get("ok") or shots.exists():
                raise RuntimeError(f"Failed Shot: {resp}")
            print(f"Failed delete and failed Shot are shown PASS ({text!r})")
            # Typed folders, and a toolbar that does not keep Enter and Esc for ever.
            home = client.send({"action": "set_output_folder", "path": "~/T07c"})["state"]
            if home["settings"]["output_folder"] != str(Path.home() / "T07c"):
                raise RuntimeError(f"~ not expanded: {home['settings']['output_folder']}")
            if client.send({"action": "set_output_folder", "path": "T07c"}).get("ok"):
                raise RuntimeError("A folder that is not a full path was accepted.")
            client.send({"action": "open_toolbar"})
            until("toolbar", lambda: ui()["toolbar_visible"])
            until("toolbar closes by itself", lambda: not ui()["toolbar_visible"], timeout=20)
            print("Typed folder and toolbar timeout PASS")

            window = lambda close=False: client.send({"action": "settings_window", "close": close})["open"]
            if window():
                raise RuntimeError("Settings was already open.")
            subprocess.run(["/usr/bin/open", str(APP)], check=True)
            until("Settings after opening PandaShot again", window)
            window(True)
            until("Settings closed", lambda: not window())
            time.sleep(1.0)
            client.send({"action": "get_state"}, timeout=5.0)
            print("Opening again shows Settings, closing Settings keeps PandaShot running PASS")
        finally:
            client.quit()
    print("T07c PASSED")


if __name__ == "__main__":
    main()
