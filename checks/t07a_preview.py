"""T07a verification: preview rename, copy file URL, Trash delete, exclusion."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gui_client as gc  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
import t04_screenshot as t04  # noqa: E402


def sha256_file(path: Path) -> str:
    """Return lowercase SHA-256 hex digest of path."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_clipboard_text() -> str:
    """Read current plain-text clipboard via pbpaste."""
    return subprocess.check_output(["/usr/bin/pbpaste"], text=True)


def write_clipboard_text(text: str) -> None:
    """Write plain text to clipboard via pbcopy."""
    subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, check=True)


def read_clipboard_file_url() -> str | None:
    """Return file path if NSPasteboard contains a real file URL reference."""
    swift_code = (
        "import AppKit\n"
        "let pb = NSPasteboard.general\n"
        "if let urls = pb.readObjects(forClasses: [NSURL.self], "
        "options: [.urlReadingFileURLsOnly: true]) as? [URL], let first = urls.first {\n"
        "  print(first.path)\n"
        "  exit(0)\n"
        "}\n"
        "exit(1)\n"
    )
    proc = subprocess.run(
        ["/usr/bin/swift", "-"],
        input=swift_code,
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return None


def pdf_words(path: Path) -> int:
    """Return the number of characters of searchable text on page 1."""
    with pdfium.PdfDocument(path) as doc:
        return doc[0].get_textpage().count_chars()


def check_save_series(
    client: gc.AppClient, out_dir: Path, folder: Path, cfg_dir: Path
) -> None:
    """Save reuses the Save As folder; text follows a PDF moved or deleted meanwhile."""
    saved = json.loads((cfg_dir / "settings.json").read_text(encoding="utf-8"))
    if saved["last_save_folder"] != str(folder):
        raise RuntimeError(f"Save As folder not remembered: {saved}")
    base = {
        "action": "take_shot", "mode": "screen", "out_dir": str(out_dir),
        "title": "Series", "show_preview": True, "wait_text": False,
    }
    before = set(folder.glob("*.pdf"))
    ready: list[int] = []
    for _ in range(3):
        shot = client.send(base)
        first = Path(shot["pdf_path"])
        ready.append(int(shot["ready_ms"]))
        ui = client.send({"action": "get_state"})["ui"]
        if not ui["preview_visible"] or folder.name not in ui["preview_note"]:
            raise RuntimeError(f"Preview or Save hint missing: {ui}")
        client.send({"action": "test_ui", "what": "save_click"})
        gc.wait_ui(client, "preview_visible", False)
        if first.exists():
            raise RuntimeError("Save left the PDF in the first folder.")
    new = sorted(set(folder.glob("*.pdf")) - before)
    if len(new) != 3:
        raise RuntimeError(f"Expected 3 saved PDFs, got {new}")
    early = [pdf_words(p) for p in new]
    # Deleted straight after the Shot: the text step must not bring it back.
    gone = Path(client.send({**base, "show_preview": False, "title": "Gone"})["pdf_path"])
    gone.unlink()
    deadline = time.monotonic() + 25.0
    while time.monotonic() < deadline and not all(pdf_words(p) for p in new):
        time.sleep(0.2)
    late = [pdf_words(p) for p in new]
    # This Shot is recognised last, so once it is back, the deleted one is done too.
    last = client.send({**base, "show_preview": False, "wait_text": True})
    if not all(late) or not last["ocr_words_count"]:
        raise RuntimeError(f"Searchable text missing: {early} -> {late}, {last}")
    if gone.exists() or list(out_dir.glob(".pandashot*")) or list(folder.glob(".pandashot*")):
        raise RuntimeError("A deleted PDF came back, or a temporary file was left.")
    print(f"Save series PASS: 3 in a row, preview ready in {ready} ms, text {early} -> {late}.")


def main() -> int:
    """Run all T07a preview checks."""
    print("=== T07a: Preview after Shot verification ===")
    gc.ensure_helpers_built()
    app_path = gc.get_app_path()
    if not os.environ.get("PANDASHOT_APP", "").strip():
        env = os.environ.copy()
        env["MACOSX_DEPLOYMENT_TARGET"] = "13.0"
        subprocess.run(["cargo", "test"], cwd=gc.REPO_ROOT / "src-tauri", env=env, check=True)

    prior_clipboard = read_clipboard_text()
    stop_timeouts = 0
    trash_cleanup: list[Path] = []

    try:
        # Negative test: plain-text path on clipboard must NOT pass file-URL check.
        write_clipboard_text("/tmp/fake.pdf")
        if read_clipboard_file_url() is not None:
            raise RuntimeError("Negative test failed: plain text accepted as file URL.")
        print("Negative clipboard self-test PASS: plain text path rejected.")

        with tempfile.TemporaryDirectory(prefix="pandashot_t07a_") as tmp_name:
            tmp = Path(tmp_name)
            cfg_dir = tmp / "cfg"
            ctrl_dir = tmp / "ctrl"
            out_dir = tmp / "out"
            out_dir.mkdir()

            client = gc.AppClient(app_path, cfg_dir, ctrl_dir)
            client.start()
            try:
                # 1. Take a real Shot (triggers preview) -> test Rename & Copy.
                shot1 = client.send(
                    {
                        "action": "take_shot",
                        "mode": "screen",
                        "out_dir": str(out_dir),
                        "title": "FirstPreview",
                        "show_preview": True,
                    }
                )
                if not shot1.get("ok"):
                    raise RuntimeError(f"Shot1 failed: {shot1}")
                if shot1.get("stop_timed_out"):
                    stop_timeouts += 1
                t04.audit_stop_timeout(shot1, "t07a_shot1")

                # Existing colliding file to verify rename never overwrites.
                collide = out_dir / "PandaShot-T07a-Safe-Name.pdf"
                collide.write_bytes(b"existing-do-not-overwrite")
                collide_hash = sha256_file(collide)

                ren = client.send(
                    {"action": "preview_rename", "new_name": "PandaShot-T07a-Safe/Name"}
                )
                if not ren.get("ok"):
                    raise RuntimeError(f"Rename failed: {ren}")
                renamed_path = Path(ren["pdf_path"])
                if renamed_path.name != "PandaShot-T07a-Safe-Name 2.pdf":
                    raise RuntimeError(f"Unexpected renamed filename: {renamed_path.name}")
                if sha256_file(collide) != collide_hash:
                    raise RuntimeError("Rename overwrote existing file!")
                print(f"Rename PASS (kept .pdf, sanitized, no overwrite): {renamed_path.name}")

                # Save As: real button opens the dialog, preview waits, cancel changes nothing.
                if ren_buttons := client.send({"action": "get_state"})["ui"]["preview_buttons"]:
                    if ren_buttons != ["Open", "Save", "Save As…", "Rename", "Copy", "Delete"]:
                        raise RuntimeError(f"Unexpected preview buttons: {ren_buttons}")
                client.send({"action": "test_ui", "what": "save_as_click"})
                ui_s = gc.wait_ui(client, "save_panel_visible", True)
                time.sleep(7.0)
                st_w = client.send({"action": "get_state"})
                if not st_w["ui"]["preview_visible"]:
                    # Real typing or clicks during the check can close the dialog.
                    raise RuntimeError(
                        "Preview closed while the save dialog was open "
                        f"(dialog still open: {st_w['ui']['save_panel_visible']}, "
                        f"PDF still there: {renamed_path.is_file()})."
                    )
                client.send({"action": "test_ui", "what": "save_as_cancel"})
                gc.wait_ui(client, "save_panel_visible", False)
                if not renamed_path.is_file():
                    raise RuntimeError("Cancelling Save As lost the PDF.")
                bad = client.send({"action": "preview_save_as", "dest": str(tmp / "nope" / "x.pdf")})
                if bad.get("ok") or not renamed_path.is_file():
                    raise RuntimeError(f"Failed Save As must keep the PDF: {bad}")
                moved = tmp / "elsewhere" / "PandaShot-T07a-Moved.pdf"
                moved.parent.mkdir()
                pre_hash = sha256_file(renamed_path)
                sv = client.send({"action": "preview_save_as", "dest": str(moved)})
                if not sv.get("ok") or renamed_path.exists() or sha256_file(moved) != pre_hash:
                    raise RuntimeError(f"Save As failed: {sv}")
                gc.wait_ui(client, "preview_visible", False)
                renamed_path = moved
                client.send({"action": "show_preview", "pdf_path": str(moved)})
                gc.wait_ui(client, "preview_visible", True)
                print(f"Save As PASS (dialog name {ui_s['save_panel_name']!r}, wait, cancel, error, move, closes).")

                # Copy puts real file reference on clipboard.
                cp_resp = client.send({"action": "preview_copy"})
                if not cp_resp.get("ok"):
                    raise RuntimeError(f"Copy failed: {cp_resp}")
                clip_url = read_clipboard_file_url()
                if clip_url is None or Path(clip_url).resolve() != renamed_path.resolve():
                    raise RuntimeError(
                        f"Clipboard file URL mismatch: got={clip_url!r}, exp={renamed_path}"
                    )
                print(f"Copy file-URL PASS: {clip_url}")

                # Delete moves ONLY that invented PDF to Trash (verify dev/ino/size + hash if readable).
                target_hash = sha256_file(renamed_path)
                orig_stat = os.stat(renamed_path)
                del_resp = client.send({"action": "preview_delete"})
                if not del_resp.get("ok") or not del_resp.get("trashed_path"):
                    raise RuntimeError(f"Delete failed: {del_resp}")
                if renamed_path.exists():
                    raise RuntimeError("Deleted PDF still exists in output folder!")
                trashed_path = Path(str(del_resp["trashed_path"]))
                trash_dir = Path.home() / ".Trash"
                if trashed_path.parent.resolve() != trash_dir.resolve():
                    raise RuntimeError(f"Trashed file not inside ~/.Trash: {trashed_path}")
                if not trashed_path.is_file():
                    raise RuntimeError(f"Trashed file missing: {trashed_path}")
                tr_stat = os.stat(trashed_path)
                if (
                    tr_stat.st_dev != orig_stat.st_dev
                    or tr_stat.st_ino != orig_stat.st_ino
                    or tr_stat.st_size != orig_stat.st_size
                ):
                    raise RuntimeError(
                        f"Trash stat mismatch: orig={(orig_stat.st_dev, orig_stat.st_ino, orig_stat.st_size)} "
                        f"trash={(tr_stat.st_dev, tr_stat.st_ino, tr_stat.st_size)}"
                    )
                trash_cleanup.append(trashed_path)
                try:
                    trashed_hash = sha256_file(trashed_path)
                    if trashed_hash != target_hash:
                        raise RuntimeError("Trashed PDF SHA-256 mismatch!")
                    print(
                        f"Delete-to-Trash PASS: {trashed_path.name} "
                        "(dev/ino/size and SHA-256 verified)."
                    )
                except PermissionError:
                    print(
                        f"Delete-to-Trash PASS (inode/dev/size={tr_stat.st_ino}/{tr_stat.st_dev}/{tr_stat.st_size} "
                        f"at {trashed_path}); Trash SHA-256 read: NOT TESTED "
                        "(macOS Privacy blocks reading ~/.Trash without Full Disk Access)."
                    )
                if not collide.exists() or sha256_file(collide) != collide_hash:
                    raise RuntimeError("Delete disturbed sibling file!")

                check_save_series(client, out_dir, moved.parent, cfg_dir)

                # 2. Preview visible just before second Shot & excluded with 0 diffs.
                ready_file = tmp / "pat_ready.json"
                pat_proc = subprocess.Popen(
                    [str(gc.PATTERN_LOW_BIN), "--ready-file", str(ready_file)]
                )
                try:
                    if not gc.wait_for_file(ready_file, timeout=10.0):
                        raise RuntimeError("Low pattern window did not become ready.")
                    scale = float(json.loads(ready_file.read_text(encoding="utf-8"))["scale"])

                    client.send({"action": "set_show_shot_button", "show": False})
                    time.sleep(0.25)
                    ref_img, ref_icc = t04.take_ref(tmp / "ref.png", scale)

                    # Show preview (and hover-pause so it stays visible during Shot).
                    client.send({"action": "show_preview", "pdf_path": str(collide)})
                    client.send({"action": "preview_hover", "hovered": True})
                    time.sleep(0.25)
                    st_prev = client.send({"action": "get_state"})
                    prev_wid = int(st_prev["ui"]["preview_window_id"])
                    layer = gc.get_window_layer(prev_wid, gc.BUNDLE_ID)
                    if layer is None or layer < 25:
                        raise RuntimeError(f"Preview not raised on screen: {layer}")

                    shot2 = client.send(
                        {
                            "action": "take_shot",
                            "mode": "screen",
                            "out_dir": str(out_dir),
                            "show_preview": False,
                        }
                    )
                    if not shot2.get("ok"):
                        raise RuntimeError(f"Shot2 failed: {shot2}")
                    if shot2.get("stop_timed_out"):
                        stop_timeouts += 1
                    t04.audit_stop_timeout(shot2, "t07a_preview_excl")
                    ok, msg = t04.compare_pdf_to_ref(
                        Path(shot2["pdf_path"]), ref_img, ref_icc, scale
                    )
                    if not ok:
                        raise RuntimeError(f"Preview leaked into second Shot: {msg}")
                    print(f"Preview exclusion PASS (wid={prev_wid}, layer={layer}): {msg}")
                finally:
                    pat_proc.terminate()
                    pat_proc.wait(timeout=5)
            finally:
                client.quit()
    finally:
        write_clipboard_text(prior_clipboard)
        for item in trash_cleanup:
            try:
                item.unlink(missing_ok=True)
            except OSError:
                pass

    print(f"T07a stop_timeouts={stop_timeouts}")
    print("PASS: T07a automated preview checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
