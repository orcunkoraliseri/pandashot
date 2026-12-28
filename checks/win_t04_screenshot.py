"""WT04: Screen Shot start-to-finish (0-diff @ 150% DPI, ICC, exclusion + negative test, title, unsaved/)."""

from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t00_trial as wt00  # noqa: E402


def run_unexcluded_negative_test(exe: Path, tmp: Path, ref_img, ref_icc: bytes, scale: float) -> None:
    """Prove our pixel check catches a visible magenta window when WDA_EXCLUDEFROMCAPTURE is NOT set."""
    # Spawn a small magenta topmost window WITHOUT WDA_EXCLUDEFROMCAPTURE over the center.
    script = r"""
import ctypes, json, sys, time
from ctypes import wintypes
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
ready = sys.argv[1]
W, H = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON), ("hCursor", wintypes.HICON),
                ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]
class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]
def wnd_proc(hwnd, msg, wp, lp):
    if msg == 0x000F:
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        rc = wintypes.RECT(0, 0, 200, 120)
        br = gdi32.CreateSolidBrush(235 | (50 << 8) | (245 << 16))
        user32.FillRect(hdc, ctypes.byref(rc), br)
        gdi32.DeleteObject(br)
        user32.EndPaint(hwnd, ctypes.byref(ps))
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)
proc = WNDPROC(wnd_proc)
hinst = kernel32.GetModuleHandleW(None)
wc = WNDCLASSW()
wc.lpfnWndProc = proc
wc.hInstance = hinst
wc.lpszClassName = "PandaShotNegUnexclClass"
user32.RegisterClassW(ctypes.byref(wc))
hwnd = user32.CreateWindowExW(0x00000088, "PandaShotNegUnexclClass", "Neg", 0x90000000, W//2 - 100, H//2 - 60, 200, 120, 0, 0, hinst, 0)
user32.ShowWindow(hwnd, 5)
user32.UpdateWindow(hwnd)
msg = wintypes.MSG()
end = time.monotonic() + 0.25
while time.monotonic() < end:
    while user32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, 1):
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    time.sleep(0.01)
with open(ready, "w") as f: json.dump({"hwnd": int(hwnd)}, f)
while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
    user32.TranslateMessage(ctypes.byref(msg))
    user32.DispatchMessageW(ctypes.byref(msg))
"""
    ready = tmp / "neg_ready.json"
    p = subprocess.Popen([sys.executable, "-c", script, str(ready)])
    try:
        if not wc.wait_for_file(ready, timeout=10.0):
            raise RuntimeError("Negative unexcluded window did not start.")
        st_path = tmp / "neg_st.json"
        subprocess.run(
            [
                str(exe),
                "--shot",
                "screen",
                "--out",
                str(tmp / "neg_out"),
                "--config-dir",
                str(tmp / "cfg"),
                "--status-file",
                str(st_path),
            ],
            check=True,
            timeout=45,
        )
        st = json.loads(st_path.read_text(encoding="utf-8"))
        try:
            wt00.compare_exact(Path(st["pdf_path"]), ref_img, ref_icc, scale)
            raise RuntimeError("Negative exclusion test FAILED: unexcluded magenta window was not detected!")
        except RuntimeError as err:
            if "Pixel mismatch" not in str(err):
                raise
            print(f"Exclusion negative self-test PASS: unexcluded window caught ({err}).")
    finally:
        p.terminate()
        p.wait(timeout=5)


def main() -> int:
    print("=== WT04: Screen Shot start-to-finish verification ===")
    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Executable not found: {exe}")

    if not os.environ.get("PANDASHOT_EXE", "").strip():
        subprocess.run(
            ["cargo", "test"],
            cwd=wc.REPO_ROOT / "src-tauri",
            env=wc.get_cargo_env(),
            check=True,
        )

    with tempfile.TemporaryDirectory(prefix="pandashot_wt04_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"

        with wc.pattern_window(tmp):
            ref_img, ref_icc, scale = wc.capture_bitblt_reference()
            wc.verify_pattern_markers(ref_img, scale)

            # 1. Plain Screen Shot + missing folder creation
            out1 = tmp / "missing_folder" / "sub"
            st1_path = tmp / "st1.json"
            subprocess.run(
                [
                    str(exe),
                    "--shot",
                    "screen",
                    "--out",
                    str(out1),
                    "--config-dir",
                    str(cfg),
                    "--status-file",
                    str(st1_path),
                ],
                check=True,
                timeout=45,
            )
            st1 = json.loads(st1_path.read_text(encoding="utf-8"))
            if not st1.get("ok"):
                raise RuntimeError(f"Plain Screen Shot failed: {st1}")
            msg1 = wt00.compare_exact(Path(st1["pdf_path"]), ref_img, ref_icc, scale)
            print(f"Plain Screen Shot + missing folder PASS: {msg1}")

            # 2. Visible magenta PandaShot test window -> visible & WDA_EXCLUDEFROMCAPTURE & 0 diffs
            out2 = tmp / "with_win"
            st2_path = tmp / "st2.json"
            win_ready = tmp / "win_ready.json"
            proceed = tmp / "proceed.flag"
            proc = subprocess.Popen(
                [
                    str(exe),
                    "--shot",
                    "screen",
                    "--out",
                    str(out2),
                    "--config-dir",
                    str(cfg),
                    "--status-file",
                    str(st2_path),
                    "--test-visible-window",
                    "--window-ready",
                    str(win_ready),
                    "--proceed-file",
                    str(proceed),
                ]
            )
            if not wc.wait_for_file(win_ready, timeout=10.0):
                proc.terminate()
                raise RuntimeError("Visible test window did not appear.")
            wid = int(wc.read_json_retry(win_ready)["window_id"])
            winfo = wc.get_window_info(wid)
            proceed.write_text("go\n", encoding="utf-8")
            proc.wait(timeout=45)
            if not (winfo["visible"] and not winfo["cloaked"] and winfo["topmost"] and winfo["affinity"] == 0x11):
                raise RuntimeError(f"Visible test window invalid: {winfo}")
            st2 = json.loads(st2_path.read_text(encoding="utf-8"))
            msg2 = wt00.compare_exact(Path(st2["pdf_path"]), ref_img, ref_icc, scale)
            print(f"Visible excluded window PASS (hwnd=0x{wid:x}): {msg2}")

            # 3. Negative test: unexcluded window must fail pixel comparison
            run_unexcluded_negative_test(exe, tmp, ref_img, ref_icc, scale)

            # 4. Unwritable folder (via icacls deny) -> saved to unsaved/, unwritable dir stays empty
            st3_path = tmp / "st3.json"
            ro_path = tmp / "readonly_dir"
            with wc.unwritable_dir(ro_path) as ro_dir:
                subprocess.run(
                    [
                        str(exe),
                        "--shot",
                        "screen",
                        "--out",
                        str(ro_dir),
                        "--config-dir",
                        str(cfg),
                        "--status-file",
                        str(st3_path),
                    ],
                    check=True,
                    timeout=45,
                )
            if list(ro_path.iterdir()):
                raise RuntimeError(f"Unwritable dir not empty: {list(ro_path.iterdir())}")
            st3 = json.loads(st3_path.read_text(encoding="utf-8"))
            if not (st3.get("ok") and st3.get("saved_to_unsaved") and st3.get("folder_warning")):
                raise RuntimeError(f"Unwritable folder fallback failed: {st3}")
            saved_path = Path(st3["pdf_path"])
            if not saved_path.is_file() or "unsaved" not in saved_path.parts:
                raise RuntimeError(f"Fallback PDF not in unsaved/: {saved_path}")
            msg3 = wt00.compare_exact(saved_path, ref_img, ref_icc, scale)
            print(f"Unwritable folder fallback PASS: {saved_path.name} ({msg3})")

        # 5. Frontmost non-PandaShot window title
        with wc.titled_window(tmp, "InventedWT04Title"):
            st4_path = tmp / "st4.json"
            subprocess.run(
                [
                    str(exe),
                    "--shot",
                    "screen",
                    "--out",
                    str(tmp / "title_out"),
                    "--config-dir",
                    str(cfg),
                    "--status-file",
                    str(st4_path),
                ],
                check=True,
                timeout=45,
            )
            st4 = json.loads(st4_path.read_text(encoding="utf-8"))
            pdf_name = Path(st4["pdf_path"]).name
            if not pdf_name.startswith("InventedWT04Title "):
                raise RuntimeError(f"Expected filename starting with 'InventedWT04Title ', got {pdf_name!r}")
            print(f"Frontmost non-PandaShot window title PASS: {pdf_name}")

    print("Second monitor: NOT TESTED | HDR: NOT TESTED")
    print("PASS: WT04 Screen Shot checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
