"""WT07a: Post-Shot preview (real mouse hover onto child button & off, Esc cancels rename, Copy/Rename error notes, Save, Save As, Delete to Recycle Bin, Copy CF_HDROP, excluded)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import tempfile
import time

import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t00_trial as wt00  # noqa: E402

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
user32.SetWindowTextW.restype = wintypes.BOOL
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def _find_child_button_rect(parent_hwnd: int, label: str) -> tuple[int, int, int, int] | None:
    found: list[tuple[int, int, int, int]] = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(hwnd, buf, 128)
        if buf.value == label:
            rc = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                found.append((rc.left, rc.top, rc.right, rc.bottom))
        return True

    user32.EnumChildWindows(parent_hwnd, WNDENUMPROC(cb), 0)
    return found[0] if found else None


def _move_mouse_real(x: int, y: int) -> None:
    """Move the real Windows cursor and send a real mouse move event so Win32 delivers WM_MOUSEMOVE/WM_SETCURSOR."""
    MOUSEEVENTF_MOVE = 0x0001
    user32.SetCursorPos(int(x), int(y))
    user32.mouse_event(MOUSEEVENTF_MOVE, 0, 0, 0, 0)


def main() -> int:
    print("=== WT07a: Post-Shot preview verification ===")
    exe = wc.get_exe_path()
    saved_clip = wc.get_clipboard_text()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt07a_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"
        shots = tmp / "shots"
        save_dir = tmp / "saved_dir"
        save_dir.mkdir()

        client = wc.AppClient(exe, cfg, tmp / "ctl")
        client.start()
        try:
            # 1. Take first Shot with preview visible
            with wc.pattern_window(tmp):
                ref_img, ref_icc, scale = wc.capture_bitblt_reference()
                wc.verify_pattern_markers(ref_img, scale)
                s1 = client.send({"action": "take_shot", "mode": "screen", "out_dir": str(shots), "show_preview": True})
                if not s1.get("ok"):
                    raise RuntimeError(f"First Shot failed: {s1}")
                ui = wc.wait_ui(client, "preview_visible", True)
                if ui["preview_buttons"] != ["Open", "Save", "Save As…", "Rename", "Copy", "Delete"]:
                    raise RuntimeError(f"Unexpected preview buttons: {ui['preview_buttons']}")

                # Second Shot while preview is on screen -> preview excluded (0 diffs)
                s2 = client.send({"action": "take_shot", "mode": "screen", "out_dir": str(shots), "show_preview": True})
                msg = wt00.compare_exact(Path(s2["pdf_path"]), ref_img, ref_icc, scale)
                print(f"Preview excluded from second Shot PASS: {msg}")

            # 2. Real mouse hover: move onto preview background, then onto child Save button -> stays open past 6s;
            #    then move swiftly straight off the Save button outside the preview -> closes within 10s!
            ui = client.send({"action": "get_state"})["ui"]
            pv_hwnd = int(ui["preview_window_id"])
            pv_frame = ui["preview_frame"]
            save_rect = _find_child_button_rect(pv_hwnd, "Save")
            if not save_rect:
                raise RuntimeError("Could not locate live Save child button HWND in preview window!")
            # Move onto preview background first, then onto child Save button center.
            _move_mouse_real(int(pv_frame[0] + 20), int(pv_frame[1] + 20))
            time.sleep(0.15)
            save_cx = (save_rect[0] + save_rect[2]) // 2
            save_cy = (save_rect[1] + save_rect[3]) // 2
            _move_mouse_real(save_cx, save_cy)
            time.sleep(6.6)
            if not client.send({"action": "get_state"})["ui"]["preview_visible"]:
                raise RuntimeError("Preview closed while real mouse hovered over Save button!")
            # Move straight off the Save button to far outside the preview window.
            _move_mouse_real(10, 10)
            wc.wait_ui(client, "preview_visible", False, timeout=10.0)
            print("Preview 6s auto-close & real child-button hover pause/leave PASS.")

            # 3. Esc cancels Rename and restores original filename without modifying file on disk
            p1 = Path(s1["pdf_path"])
            client.send({"action": "show_preview", "pdf_path": str(p1)})
            wc.wait_ui(client, "preview_visible", True)
            client.send({"action": "preview_hover", "hovered": True})
            client.send({"action": "test_ui", "what": "rename_click"})
            ui_ren = wc.wait_ui(client, "preview_renaming", True)
            edit_hwnd = int(ui_ren["preview_edit_hwnd"])
            user32.SetWindowTextW(edit_hwnd, "ShouldBeCancelled.pdf")
            WM_KEYDOWN = 0x0100
            VK_ESCAPE = 0x1B
            user32.PostMessageW(edit_hwnd, WM_KEYDOWN, VK_ESCAPE, 0)
            ui_after_esc = wc.wait_ui(client, "preview_renaming", False)
            if ui_after_esc["preview_edit_text"] != p1.name:
                raise RuntimeError(
                    f"Esc did not restore original filename: got {ui_after_esc['preview_edit_text']!r}, exp {p1.name!r}"
                )
            if not p1.is_file():
                raise RuntimeError("Esc rename cancel unexpectedly renamed or removed the file!")
            print("Preview Esc cancels Rename PASS.")

            # 4. Copy failure (locked clipboard) & Rename failure (locked file) show visible warning notes
            lock_hwnd = user32.CreateWindowExW(0, "STATIC", "clip_lock", 0, 0, 0, 0, 0, 0, 0, 0, 0)
            if not lock_hwnd or not user32.OpenClipboard(lock_hwnd):
                if lock_hwnd:
                    user32.DestroyWindow(lock_hwnd)
                raise RuntimeError("Could not lock clipboard for Copy failure test")
            try:
                client.send({"action": "test_ui", "what": "copy_click"})
                wc.until(
                    "copy failure warning note",
                    lambda: "Not copied" in client.send({"action": "get_state"})["ui"]["preview_note"],
                    timeout=5.0,
                )
            finally:
                user32.CloseClipboard()
                user32.DestroyWindow(lock_hwnd)
            print("Preview Copy failure warning note PASS.")

            GENERIC_READ = 0x80000000
            OPEN_EXISTING = 3
            FILE_ATTRIBUTE_NORMAL = 0x80
            INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
            # Hold exclusive lock (dwShareMode=0) so rename fails on Windows.
            lock_h = kernel32.CreateFileW(str(p1), GENERIC_READ, 0, None, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None)
            if lock_h == INVALID_HANDLE_VALUE:
                raise RuntimeError(f"Could not exclusively lock {p1} for Rename failure test")
            try:
                r_fail = client.send({"action": "preview_rename", "new_name": "LockedShouldFail"})
                if r_fail.get("ok"):
                    raise RuntimeError(f"Locked PDF rename unexpectedly succeeded: {r_fail}")
                ui_rf = client.send({"action": "get_state"})["ui"]
                if not ui_rf["preview_note"].startswith("Not renamed"):
                    raise RuntimeError(f"Rename failure did not show warning note: {ui_rf['preview_note']!r}")
                if ui_rf["preview_edit_text"] != p1.name:
                    raise RuntimeError(f"Rename failure did not keep original filename in edit box: {ui_rf['preview_edit_text']!r}")
            finally:
                kernel32.CloseHandle(lock_h)
            print("Preview Rename failure warning note PASS.")

            # 5. Rename keeps .pdf, sanitizes, never overwrites
            r1 = client.send({"action": "preview_rename", "new_name": "CON"})
            if not r1.get("ok") or Path(r1["pdf_path"]).name != "CON_.pdf":
                raise RuntimeError(f"Windows reserved rename failed: {r1}")
            p1 = Path(r1["pdf_path"])
            p2 = Path(s2["pdf_path"])
            client.send({"action": "show_preview", "pdf_path": str(p2)})
            client.send({"action": "preview_hover", "hovered": True})
            r2 = client.send({"action": "preview_rename", "new_name": "CON"})
            if not r2.get("ok") or Path(r2["pdf_path"]).name != "CON_ 2.pdf":
                raise RuntimeError(f"No-overwrite rename failed: {r2}")
            p2 = Path(r2["pdf_path"])
            print("Preview Rename (Windows-safe & no-overwrite) PASS.")

            # 6. Copy puts real CF_HDROP file path on Windows clipboard
            cp = client.send({"action": "preview_copy"})
            if not cp.get("ok"):
                raise RuntimeError(f"Copy failed: {cp}")
            files = wc.read_clipboard_files()
            if not files or Path(files[0]).resolve() != p2.resolve():
                raise RuntimeError(f"Clipboard CF_HDROP mismatch: got={files}, exp={p2}")
            print(f"Preview Copy CF_HDROP PASS: {files[0]}")

            # 7. Save As moves file and remembers folder; 3 rapid Save Shots land there with OCR
            dest = save_dir / "moved.pdf"
            sa = client.send({"action": "preview_save_as", "dest": str(dest)})
            if not sa.get("ok") or not dest.is_file() or p2.exists():
                raise RuntimeError(f"Save As move failed: {sa}")
            wc.wait_ui(client, "preview_visible", False)

            for idx in range(3):
                client.send(
                    {
                        "action": "take_shot",
                        "mode": "screen",
                        "out_dir": str(shots),
                        "title": f"Rapid{idx}",
                        "show_preview": True,
                        "wait_text": False,
                    }
                )
                wc.wait_ui(client, "preview_visible", True)
                client.send({"action": "test_ui", "what": "save_click"})
                wc.wait_ui(client, "preview_visible", False)
            time.sleep(3.0)
            saved_pdfs = sorted(save_dir.glob("Rapid*.pdf"))
            if len(saved_pdfs) != 3:
                raise RuntimeError(f"Expected 3 Rapid PDFs in {save_dir}, got {saved_pdfs}")
            for sp in saved_pdfs:
                doc = pdfium.PdfDocument(str(sp))
                if len(doc) != 1:
                    raise RuntimeError(f"Invalid rapid PDF: {sp}")
                doc.close()
            print("Save As + 3 rapid Save Shots PASS.")

            # 8. Delete before OCR finishes must NOT resurrect the file
            s_del = client.send(
                {
                    "action": "take_shot",
                    "mode": "screen",
                    "out_dir": str(shots),
                    "title": "DeleteBeforeText",
                    "show_preview": True,
                    "wait_text": False,
                }
            )
            del_path = Path(s_del["pdf_path"])
            wc.wait_ui(client, "preview_visible", True)
            d_resp = client.send({"action": "preview_delete"})
            if not d_resp.get("ok") or del_path.exists():
                raise RuntimeError(f"Delete to Recycle Bin failed: {d_resp}")
            time.sleep(2.5)
            if del_path.exists():
                raise RuntimeError("Deleted PDF was resurrected by background OCR!")
            print(f"Delete to Recycle Bin & no-resurrection PASS ({d_resp.get('trashed_path')}).")
        finally:
            wc.park_cursor_away()
            client.quit()
            if saved_clip is not None:
                wc.set_clipboard_text(saved_clip)

    print("PASS: WT07a Preview checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
