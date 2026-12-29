"""Shared Windows GUI, Win32 pattern, reference capture, and IPC helpers for WT00-WT09."""

from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Iterator

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
DEFAULT_TARGET_DIR = Path(
    os.environ.get("CARGO_TARGET_DIR", str(LOCAL_APPDATA / "pandashot-target"))
)
DEFAULT_RELEASE_EXE = DEFAULT_TARGET_DIR / "release" / "pandashot.exe"
DEFAULT_DEBUG_EXE = DEFAULT_TARGET_DIR / "debug" / "pandashot.exe"

MARKER_A_RGB = (18, 173, 229)
MARKER_B_RGB = (229, 77, 18)

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi
shell32 = ctypes.windll.shell32

user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = wintypes.BOOL
shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
shell32.DragQueryFileW.restype = wintypes.UINT

# Enable PerMonitorV2 DPI awareness in the check process itself.
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass


def get_exe_path() -> Path:
    """Return path to pandashot.exe from PANDASHOT_EXE or build output."""
    override = os.environ.get("PANDASHOT_EXE", "").strip()
    if override:
        return Path(override)
    if DEFAULT_RELEASE_EXE.is_file():
        return DEFAULT_RELEASE_EXE
    return DEFAULT_DEBUG_EXE


def get_cargo_env() -> dict[str, str]:
    """Return environment with cargo, WinLibs mingw64, and CARGO_TARGET_DIR outside OneDrive."""
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(DEFAULT_TARGET_DIR)
    cargo_bin = str(Path.home() / ".cargo" / "bin")
    mingw_bin = str(LOCAL_APPDATA / "pandashot-tools" / "mingw64" / "bin")
    env["PATH"] = f"{cargo_bin};{mingw_bin};{env.get('PATH', '')}"
    return env


def wait_for_file(path: Path, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if path.is_file() and path.stat().st_size > 0:
                return True
        except OSError:
            pass
        time.sleep(0.05)
    return False


def read_json_retry(path: Path, timeout: float = 5.0) -> dict[str, object]:
    """Read JSON from path, retrying transient Windows sharing violations after atomic rename."""
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (PermissionError, OSError, json.JSONDecodeError) as err:
            last_err = err
            time.sleep(0.04)
    raise RuntimeError(f"Could not read JSON from {path}: {last_err}")


def until(label: str, predicate, timeout: float = 10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        val = predicate()
        if val:
            return val
        time.sleep(0.08)
    raise RuntimeError(f"Timed out waiting for: {label}")


def wait_ui(client: "AppClient", key: str, want: object, timeout: float = 8.0) -> dict:
    deadline = time.monotonic() + timeout
    ui: dict = {}
    while time.monotonic() < deadline:
        ui = client.send({"action": "get_state"})["ui"]
        if ui.get(key) == want:
            return ui
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {key}={want!r}: {ui}")


def get_primary_monitor_metrics() -> tuple[int, int, float]:
    """Return (phys_w, phys_h, scale) of the primary monitor."""
    phys_w = int(user32.GetSystemMetrics(0))
    phys_h = int(user32.GetSystemMetrics(1))
    dpi = int(user32.GetDpiForSystem())
    scale = dpi / 96.0 if dpi > 0 else 1.0
    return phys_w, phys_h, scale


def get_primary_icc_bytes() -> bytes:
    """Read raw ICC/ICM bytes associated with the primary display."""
    hdc = user32.GetDC(0)
    try:
        size = wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(512)
        ok = gdi32.GetICMProfileW(hdc, ctypes.byref(size), buf)
        if ok and buf.value:
            p = Path(buf.value)
            if p.is_file():
                return p.read_bytes()
    finally:
        user32.ReleaseDC(0, hdc)
    fallback = Path(r"C:\Windows\System32\spool\drivers\color\sRGB Color Space Profile.icm")
    return fallback.read_bytes() if fallback.is_file() else b""


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def capture_bitblt_reference() -> tuple[Image.Image, bytes, float]:
    """Capture primary monitor independently using Win32 BitBlt (SRCCOPY)."""
    w, h, scale = get_primary_monitor_metrics()
    hdc_screen = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, w, h)
    old = gdi32.SelectObject(hdc_mem, hbmp)
    try:
        SRCCOPY = 0x00CC0020
        gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, 0, 0, SRCCOPY)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB
        buf = (ctypes.c_ubyte * (w * h * 4))()
        gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bmi), 0)
        img = Image.frombuffer("RGBA", (w, h), bytes(buf), "raw", "BGRA", 0, 1).convert("RGB")
    finally:
        gdi32.SelectObject(hdc_mem, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc_screen)
    return img, get_primary_icc_bytes(), scale


def park_cursor_away() -> None:
    """Park mouse cursor at bottom-left corner away from pattern markers."""
    _, h, _ = get_primary_monitor_metrics()
    user32.SetCursorPos(4, h - 4)


def pixel_close(actual: tuple[int, int, int], expected: tuple[int, int, int], tol: int = 4) -> bool:
    return all(abs(a - e) <= tol for a, e in zip(actual, expected))


def verify_pattern_markers(img: Image.Image, scale: float) -> None:
    ma = (int(70 * scale), int(90 * scale))
    mb = (int(120 * scale), int(90 * scale))
    pa = img.getpixel(ma)
    pb = img.getpixel(mb)
    if not (pixel_close(pa, MARKER_A_RGB) and pixel_close(pb, MARKER_B_RGB)):
        raise RuntimeError(
            f"Pattern markers missing in reference at scale={scale}: "
            f"A@{ma}={pa} (exp {MARKER_A_RGB}), B@{mb}={pb} (exp {MARKER_B_RGB})"
        )


def get_foreground_pid() -> int:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def get_window_info(hwnd: int) -> dict[str, object]:
    if not hwnd:
        return {"visible": False, "cloaked": True, "topmost": False, "affinity": 0, "rect": [0, 0, 0, 0], "pid": 0}
    vis = bool(user32.IsWindowVisible(hwnd))
    ex = int(user32.GetWindowLongW(hwnd, -20))  # GWL_EXSTYLE
    topmost = bool(ex & 0x00000008)  # WS_EX_TOPMOST
    cloaked = wintypes.DWORD(0)
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
    affinity = wintypes.DWORD(0)
    user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(affinity))
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {
        "visible": vis,
        "cloaked": bool(cloaked.value),
        "topmost": topmost,
        "affinity": int(affinity.value),
        "rect": [rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top],
        "pid": int(pid.value),
    }


def read_clipboard_files() -> list[str]:
    """Return file paths stored on the Windows clipboard under CF_HDROP."""
    CF_HDROP = 15
    if not user32.OpenClipboard(0):
        return []
    try:
        hdrop = user32.GetClipboardData(CF_HDROP)
        if not hdrop:
            return []
        count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
        paths: list[str] = []
        for i in range(count):
            n = shell32.DragQueryFileW(hdrop, i, None, 0)
            buf = ctypes.create_unicode_buffer(n + 1)
            shell32.DragQueryFileW(hdrop, i, buf, n + 1)
            paths.append(buf.value)
        return paths
    finally:
        user32.CloseClipboard()


def get_clipboard_text() -> str | None:
    CF_UNICODETEXT = 13
    if not user32.OpenClipboard(0):
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str) -> None:
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    data = (text + "\0").encode("utf-16-le")
    if not user32.OpenClipboard(0):
        return
    try:
        user32.EmptyClipboard()
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        ptr = kernel32.GlobalLock(hmem)
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(hmem)
        user32.SetClipboardData(CF_UNICODETEXT, hmem)
    finally:
        user32.CloseClipboard()


@contextmanager
def unwritable_dir(path: Path) -> Iterator[Path]:
    """Make path unwritable to the current user via icacls, and always restore on exit."""
    path.mkdir(parents=True, exist_ok=True)
    user = os.environ.get("USERNAME", "")
    subprocess.run(
        ["icacls", str(path), "/deny", f"{user}:(W,AD,WD)"],
        check=True,
        capture_output=True,
    )
    try:
        yield path
    finally:
        subprocess.run(
            ["icacls", str(path), "/remove:d", user],
            check=False,
            capture_output=True,
        )


# =========================================================================
# Child-process Win32 helpers (Pattern Window, Titled Window, Hotkey Holder)
# =========================================================================
_PATTERN_SCRIPT = r"""
import ctypes, json, sys, time
from ctypes import wintypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

ready_file = sys.argv[1]
topmost = "--topmost" in sys.argv

W = user32.GetSystemMetrics(0)
H = user32.GetSystemMetrics(1)
dpi = user32.GetDpiForSystem()
scale = dpi / 96.0 if dpi > 0 else 1.0

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HICON), ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
    ]

class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC), ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT), ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32),
    ]

def rgb(r, g, b):
    return (r & 0xFF) | ((g & 0xFF) << 8) | ((b & 0xFF) << 16)

def fill(hdc, l, t, r, b, color):
    br = gdi32.CreateSolidBrush(color)
    rc = wintypes.RECT(int(l), int(t), int(r), int(b))
    user32.FillRect(hdc, ctypes.byref(rc), br)
    gdi32.DeleteObject(br)

def wnd_proc(hwnd, msg, wp, lp):
    if msg == 0x000F:  # WM_PAINT
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        fill(hdc, 0, 0, W, H, rgb(28, 34, 46))
        # Markers matching macOS pattern window coordinates (scaled by display scale)
        fill(hdc, 50 * scale, 70 * scale, 90 * scale, 110 * scale, rgb(18, 173, 229))
        fill(hdc, 100 * scale, 70 * scale, 140 * scale, 110 * scale, rgb(229, 77, 18))
        # Deterministic colour blocks & crisp 1px stripes across edges and center
        fill(hdc, 200, 120, 460, 340, rgb(60, 185, 110))
        fill(hdc, W // 2 - 180, H // 2 - 120, W // 2 + 180, H // 2 + 120, rgb(242, 198, 45))
        fill(hdc, W - 260, H - 220, W - 20, H - 20, rgb(140, 85, 220))
        for i in range(0, 120, 2):
            fill(hdc, 500 + i, 120, 501 + i, 260, rgb(250, 250, 250))
        user32.EndPaint(hwnd, ctypes.byref(ps))
        return 0
    if msg == 0x0002:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)

proc = WNDPROC(wnd_proc)
hinst = kernel32.GetModuleHandleW(None)
cls_name = "PandaShotWinPatternClass"
wc = WNDCLASSW()
wc.lpfnWndProc = proc
wc.hInstance = hinst
wc.lpszClassName = cls_name
user32.RegisterClassW(ctypes.byref(wc))

ex = 0x00000080 | 0x08000000 | (0x00000008 if topmost else 0)  # WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | optional WS_EX_TOPMOST
hwnd = user32.CreateWindowExW(ex, cls_name, "PandaShotPattern", 0x80000000, 0, 0, W, H, 0, 0, hinst, 0)
user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, W, H, 0x0010 | 0x0040)
if not topmost:
    user32.SetWindowPos(hwnd, wintypes.HWND(-2), 0, 0, 0, 0, 0x0010 | 0x0001 | 0x0002)
else:
    # Keep any existing visible PandaShot panels physically above the pattern window.
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    panel_classes = {
        "PandaShotButtonClass",
        "PandaShotToolbarClass",
        "PandaShotPreviewClass",
        "PandaShotTestPanelClass",
    }
    def _raise_panel(h, _lp):
        if h != hwnd and user32.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(h, buf, 128)
            if buf.value in panel_classes:
                user32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x0010 | 0x0001 | 0x0002)
        return True
    user32.EnumWindows(WNDENUMPROC(_raise_panel), 0)
user32.UpdateWindow(hwnd)

# Pump a moment so DWM paints cleanly before signalling ready.
msg = wintypes.MSG()
end = time.monotonic() + 0.35
while time.monotonic() < end:
    while user32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, 1):
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    time.sleep(0.01)

with open(ready_file, "w", encoding="utf-8") as f:
    json.dump({"width": W, "height": H, "scale": scale, "hwnd": int(hwnd)}, f)

while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
    user32.TranslateMessage(ctypes.byref(msg))
    user32.DispatchMessageW(ctypes.byref(msg))
"""

_TITLED_SCRIPT = r"""
import ctypes, json, sys, time
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

title = sys.argv[1]
ready_file = sys.argv[2]

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HICON), ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
    ]

def wnd_proc(hwnd, msg, wp, lp):
    if msg == 0x0002:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)

proc = WNDPROC(wnd_proc)
hinst = kernel32.GetModuleHandleW(None)
cls_name = "ExternalTitledTestWindowClass"
wc = WNDCLASSW()
wc.lpfnWndProc = proc
wc.hInstance = hinst
wc.lpszClassName = cls_name
user32.RegisterClassW(ctypes.byref(wc))

WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_EX_TOPMOST = 0x00000008
hwnd = user32.CreateWindowExW(WS_EX_TOPMOST, cls_name, title, WS_OVERLAPPEDWINDOW | 0x10000000, 180, 140, 480, 260, 0, 0, hinst, 0)
user32.ShowWindow(hwnd, 5)
user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 180, 140, 480, 260, 0x0040)
user32.SetForegroundWindow(hwnd)
user32.UpdateWindow(hwnd)

msg = wintypes.MSG()
end = time.monotonic() + 0.3
while time.monotonic() < end:
    while user32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, 1):
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    time.sleep(0.01)

with open(ready_file, "w", encoding="utf-8") as f:
    json.dump({"hwnd": int(hwnd), "pid": int(kernel32.GetCurrentProcessId())}, f)

while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
    user32.TranslateMessage(ctypes.byref(msg))
    user32.DispatchMessageW(ctypes.byref(msg))
"""

_HOTKEY_HOLDER_SCRIPT = r"""
import ctypes, json, sys, time
from ctypes import wintypes

user32 = ctypes.windll.user32
vk = int(sys.argv[1])
mods = int(sys.argv[2])
ready_file = sys.argv[3]

MOD_NOREPEAT = 0x4000
ok = bool(user32.RegisterHotKey(0, 1, mods | MOD_NOREPEAT, vk))
with open(ready_file, "w", encoding="utf-8") as f:
    json.dump({"ok": ok, "vk": vk, "mods": mods}, f)
if not ok:
    sys.exit(2)

msg = wintypes.MSG()
while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
    pass
"""


@contextmanager
def pattern_window(tmp: Path, topmost: bool = True) -> Iterator[dict[str, object]]:
    ready = tmp / f"pattern_ready_{int(time.monotonic() * 1000)}.json"
    args = [sys.executable, "-c", _PATTERN_SCRIPT, str(ready)]
    if topmost:
        args.append("--topmost")
    proc = subprocess.Popen(args)
    try:
        if not wait_for_file(ready, timeout=10.0):
            raise RuntimeError("Windows PatternWindow did not become ready.")
        info = json.loads(ready.read_text(encoding="utf-8"))
        park_cursor_away()
        time.sleep(0.2)
        yield info
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@contextmanager
def titled_window(tmp: Path, title: str) -> Iterator[dict[str, object]]:
    ready = tmp / f"titled_ready_{int(time.monotonic() * 1000)}.json"
    proc = subprocess.Popen([sys.executable, "-c", _TITLED_SCRIPT, title, str(ready)])
    try:
        if not wait_for_file(ready, timeout=10.0):
            raise RuntimeError(f"Titled window '{title}' did not become ready.")
        info = json.loads(ready.read_text(encoding="utf-8"))
        time.sleep(0.15)
        yield info
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@contextmanager
def hotkey_holder(tmp: Path, vk: int, mods: int) -> Iterator[dict[str, object]]:
    ready = tmp / f"hotkey_ready_{int(time.monotonic() * 1000)}.json"
    proc = subprocess.Popen(
        [sys.executable, "-c", _HOTKEY_HOLDER_SCRIPT, str(vk), str(mods), str(ready)]
    )
    try:
        if not wait_for_file(ready, timeout=10.0):
            raise RuntimeError("Hotkey holder did not start.")
        info = json.loads(ready.read_text(encoding="utf-8"))
        if not info.get("ok"):
            raise RuntimeError(f"Hotkey holder failed to claim hotkey: {info}")
        yield info
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


class AppClient:
    """File-IPC client for a running pandashot.exe started with --test-control-dir."""

    def __init__(self, exe_path: Path, cfg_dir: Path, ctrl_dir: Path) -> None:
        self.exe_path = exe_path
        self.cfg_dir = cfg_dir
        self.ctrl_dir = ctrl_dir
        self.seq = 0
        self.proc: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.ctrl_dir.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            [
                str(self.exe_path),
                "--config-dir",
                str(self.cfg_dir),
                "--test-control-dir",
                str(self.ctrl_dir),
            ]
        )
        deadline = time.monotonic() + 18.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"pandashot.exe exited early with code {self.proc.returncode}")
            try:
                resp = self.send({"action": "get_state"}, timeout=3.0)
                if resp.get("ok"):
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("pandashot.exe did not respond to test control IPC.")

    def send(self, payload: dict[str, object], timeout: float = 45.0) -> dict[str, object]:
        self.seq += 1
        tag = f"{self.seq:04d}"
        tmp_path = self.ctrl_dir / f"tmp_{tag}.json"
        cmd_path = self.ctrl_dir / f"cmd_{tag}.json"
        resp_path = self.ctrl_dir / f"resp_{tag}.json"
        tmp_path.write_text(json.dumps(payload), encoding="utf-8")
        tmp_path.rename(cmd_path)
        if not wait_for_file(resp_path, timeout=timeout):
            raise RuntimeError(f"Timed out waiting for response to {payload}")
        data = read_json_retry(resp_path)
        for _ in range(10):
            try:
                resp_path.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(0.03)
        return data

    def quit(self) -> None:
        if self.proc is None:
            return
        try:
            self.send({"action": "quit"}, timeout=5.0)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10.0)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
