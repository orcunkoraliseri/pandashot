"""WT11: real mouse and keyboard over a full-screen (F11) Chrome window.

Uses a temporary Chrome profile and a temporary PandaShot settings folder. Keys are sent only
while the temporary Chrome window is in front, so they cannot land in another app.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t00_trial as wt00  # noqa: E402

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
MARK = "WT11Page"
VK_RETURN, VK_ESCAPE, VK_F11, VK_CONTROL, VK_MENU = 0x0D, 0x1B, 0x7A, 0x11, 0x12

PAGE = """<!doctype html><meta charset=utf-8><title>WT11Page:</title>
<style>html,body{margin:0;height:100%;overflow:hidden;background:#f4f1e6}
textarea{position:absolute;left:40px;top:40px;width:400px;height:60px;caret-color:transparent}
#b{position:absolute;left:30%;top:30%;width:35%;height:35%;box-sizing:border-box;
background:#12ade5;border:7px solid #e54d12}</style>
<textarea autofocus spellcheck=false></textarea><div id=b></div>
<script>const t=document.querySelector('textarea');
t.oninput=()=>{document.title='WT11Page:'+t.value};t.focus()</script>"""


def text_of(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(hwnd, buf, 300)
    return buf.value


def class_at(x: int, y: int) -> str:
    root = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(root, buf, 128)
    return buf.value


def visible(cls: str):
    hwnd = user32.FindWindowW(cls, None)
    return hwnd if hwnd and user32.IsWindowVisible(hwnd) else None


def rect(hwnd) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def front_is_page() -> bool:
    return text_of(user32.GetForegroundWindow()).startswith(MARK)


def keys(*vks: int, need_page: bool = True) -> None:
    if need_page and not front_is_page():
        raise RuntimeError(f"Test page is not in front: {text_of(user32.GetForegroundWindow())!r}")
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.06)


def move(x: int, y: int) -> None:
    user32.SetCursorPos(x, y)
    user32.mouse_event(1, 0, 0, 0, 0)
    time.sleep(0.04)


def click(x: int, y: int, right: bool = False) -> None:
    move(x, y)
    user32.mouse_event(8 if right else 2, 0, 0, 0, 0)
    time.sleep(0.08)
    user32.mouse_event(16 if right else 4, 0, 0, 0, 0)
    time.sleep(0.1)


def drag(a: tuple[int, int], b: tuple[int, int]) -> None:
    move(*a)
    user32.mouse_event(2, 0, 0, 0, 0)
    for i in range(1, 9):
        move(a[0] + (b[0] - a[0]) * i // 8, a[1] + (b[1] - a[1]) * i // 8)
    user32.mouse_event(4, 0, 0, 0, 0)


def child_rect(parent, label: str) -> tuple[int, int, int, int]:
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        if text_of(hwnd) == label:
            found.append(rect(hwnd))
        return True

    user32.EnumChildWindows(parent, proto(cb), 0)
    if not found:
        raise RuntimeError(f"No {label!r} button")
    return found[0]


def middle(r: tuple[int, int, int, int]) -> tuple[int, int]:
    return (r[0] + r[2]) // 2, (r[1] + r[3]) // 2


def main() -> int:
    print("=== WT11: real mouse and keyboard over full-screen Chrome ===")
    if not CHROME.is_file():
        raise RuntimeError(f"Chrome not found: {CHROME}")
    w, h, scale = wc.get_primary_monitor_metrics()
    with tempfile.TemporaryDirectory(prefix="pandashot_wt11_", ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        page = tmp / "page.html"
        page.write_text(PAGE, encoding="utf-8")
        shots = tmp / "shots"
        shots.mkdir()
        chrome = subprocess.Popen([
            str(CHROME), f"--user-data-dir={tmp / 'chrome'}", "--no-first-run",
            "--no-default-browser-check", "--disable-sync", "--new-window", page.as_uri(),
        ])
        app = wc.AppClient(wc.get_exe_path(), tmp / "cfg", tmp / "ctl")
        try:
            wc.until("test page in front", front_is_page, timeout=20)
            page_hwnd = user32.GetForegroundWindow()
            time.sleep(1.0)
            keys(VK_F11)
            wc.until("full screen", lambda: rect(page_hwnd) == (0, 0, w, h), timeout=8)
            time.sleep(4.0)  # Chrome's own "press F11" hint fades out
            app.start()
            app.send({"action": "set_output_folder", "path": str(shots), "folder": str(shots)})
            state = app.send({"action": "get_state"})["state"]
            if state["settings"]["output_folder"] != str(shots):
                raise RuntimeError(f"Output folder was not set: {state}")

            btn = wc.until("Shot Button visible", lambda: visible("PandaShotButtonClass"))
            bx, by = middle(rect(btn))
            if class_at(bx, by) != "PandaShotButtonClass":
                raise RuntimeError(f"Shot Button is covered by {class_at(bx, by)}")
            for ch in "ABC":
                keys(ord(ch))
            wc.until("typing reaches page", lambda: text_of(page_hwnd).startswith(MARK + ":abc"))
            print("Shot Button on top of F11 Chrome, typing still works PASS.")

            keys(VK_CONTROL, VK_MENU, ord("7"))
            wc.until("shortcut opens toolbar", lambda: visible("PandaShotToolbarClass"))
            keys(VK_ESCAPE)
            wc.until("Esc closes toolbar", lambda: not visible("PandaShotToolbarClass"))
            if list(shots.glob("*.pdf")):
                raise RuntimeError("Esc saved a file")
            print("Real Ctrl+Alt+7 and Esc PASS.")

            def open_area() -> None:
                click(bx, by)
                tb = wc.until("click opens toolbar", lambda: visible("PandaShotToolbarClass"))
                click(*middle(child_rect(tb, "Area")))
                wc.until("area overlay", lambda: visible("PandaShotAreaOverlayClass"))
                time.sleep(0.25)

            def overlay_gone() -> None:
                wc.until("overlay closes", lambda: not visible("PandaShotAreaOverlayClass"))

            open_area()
            keys(VK_ESCAPE, need_page=False)
            overlay_gone()
            open_area()
            click(w // 2, h // 2)
            overlay_gone()
            time.sleep(1.0)
            if list(shots.glob("*.pdf")):
                raise RuntimeError("Cancelled Area Shot saved a file")
            print("Area Shot cancelled by Esc and by a plain click, nothing saved PASS.")

            wc.park_cursor_away()
            time.sleep(0.4)
            ref, icc, scale = wc.capture_bitblt_reference()
            x0, y0, x1, y1 = (int(w * 0.25) // 3 * 3, int(h * 0.25) // 3 * 3,
                              int(w * 0.7) // 3 * 3, int(h * 0.7) // 3 * 3)
            expected = ref.crop((x0, y0, x1, y1))
            for label, a, b in (
                ("down-right", (x0, y0), (x1, y1)), ("up-left", (x1, y1), (x0, y0)),
                ("down-left", (x1, y0), (x0, y1)), ("up-right", (x0, y1), (x1, y0)),
            ):
                before = set(shots.glob("*.pdf"))
                open_area()
                drag(a, b)
                overlay_gone()
                new = wc.until("saved PDF", lambda: set(shots.glob("*.pdf")) - before, timeout=15)
                wc.until("preview", lambda: visible("PandaShotPreviewClass"))
                time.sleep(2.5)  # searchable text is added after the first save
                print(f"  drag {label}: PASS ({wt00.compare_exact(new.pop(), expected, icc, scale)})")

            before = set(shots.glob("*.pdf"))
            app.send({"action": "set_last_mode", "mode": "screen"})
            user32.SetForegroundWindow(page_hwnd)
            wc.until("page in front again", front_is_page)
            keys(VK_CONTROL, VK_MENU, ord("7"))
            wc.until("toolbar", lambda: visible("PandaShotToolbarClass"))
            keys(VK_RETURN)
            new = wc.until("Enter saves", lambda: set(shots.glob("*.pdf")) - before, timeout=15)
            if not new.copy().pop().name.startswith(MARK):
                raise RuntimeError(f"Unexpected file name: {new}")
            time.sleep(2.0)
            keys(ord("D"))
            wc.until("typing after Shot", lambda: text_of(page_hwnd).startswith(MARK + ":abcd"))
            print("Enter takes a Screen Shot named after the page; typing goes on PASS.")
        finally:
            app.quit()
            subprocess.run(["taskkill", "/PID", str(chrome.pid), "/T", "/F"], capture_output=True)
            time.sleep(0.8)
    print("PASS: WT11 full-screen real input checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
