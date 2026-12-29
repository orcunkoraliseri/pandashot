"""WT10: English, Turkish, and French UI language support, live switching, measured label fit, translated errors, persistence, and install-language handoff."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [wintypes.HDC, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.SIZE)]
gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL

EXPECTED = {
    "en": {
        "toolbar": ["Area", "Screen"],
        "preview": ["Open", "Save", "Save As…", "Rename", "Copy", "Delete"],
        "rel_err": "full folder path",
        "sc_err": "modifier",
        "del_err": "Not deleted",
    },
    "tr": {
        "toolbar": ["Alan", "Ekran"],
        "preview": ["Aç", "Kaydet", "Farklı Kaydet…", "Ad Değiştir", "Kopyala", "Sil"],
        "rel_err": "Tam bir klasör yolu",
        "sc_err": "değiştirici",
        "del_err": "Silinemedi",
    },
    "fr": {
        "toolbar": ["Zone", "Écran"],
        "preview": ["Ouvrir", "Enregistrer", "Enregistrer sous…", "Renommer", "Copier", "Supprimer"],
        "rel_err": "chemin complet",
        "sc_err": "modification",
        "del_err": "Non supprimé",
    },
}


def measure_buttons_fit(parent_hwnd: int, expected_labels: list[str], context: str) -> None:
    """Measure every child BUTTON's live GDI text width against its client rect and parent bounds."""
    WM_GETFONT = 0x0031
    parent_rc = wintypes.RECT()
    if not user32.GetWindowRect(parent_hwnd, ctypes.byref(parent_rc)):
        raise RuntimeError(f"{context}: GetWindowRect failed for parent {parent_hwnd}")

    buttons: list[tuple[int, str, wintypes.RECT, wintypes.RECT]] = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value.lower() == "button":
            txt = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(hwnd, txt, 128)
            wrc = wintypes.RECT()
            crc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(wrc))
            user32.GetClientRect(hwnd, ctypes.byref(crc))
            buttons.append((int(hwnd), txt.value, wrc, crc))
        return True

    user32.EnumChildWindows(parent_hwnd, WNDENUMPROC(cb), 0)
    buttons.sort(key=lambda b: b[2].left)
    got_labels = [b[1] for b in buttons]
    if got_labels != expected_labels:
        raise RuntimeError(f"{context}: live child button labels {got_labels} != {expected_labels}")

    hdc = user32.GetDC(0)
    mem = gdi32.CreateCompatibleDC(hdc)
    try:
        prev_right = parent_rc.left
        for hwnd, lbl, wrc, crc in buttons:
            hfont = user32.SendMessageW(hwnd, WM_GETFONT, 0, 0)
            old_f = gdi32.SelectObject(mem, hfont) if hfont else None
            sz = wintypes.SIZE()
            if not gdi32.GetTextExtentPoint32W(mem, lbl, len(lbl), ctypes.byref(sz)):
                raise RuntimeError(f"{context}: GetTextExtentPoint32W failed for {lbl!r}")
            if old_f:
                gdi32.SelectObject(mem, old_f)

            btn_w = crc.right - crc.left
            # Require at least 8 px horizontal padding inside standard Win32 BS_PUSHBUTTON borders.
            if sz.cx + 8 > btn_w:
                raise RuntimeError(
                    f"{context}: label {lbl!r} clips! text_w={sz.cx}px + 8 > button_client_w={btn_w}px"
                )
            if wrc.left < prev_right:
                raise RuntimeError(
                    f"{context}: button {lbl!r} overlaps previous button ({wrc.left} < {prev_right})"
                )
            if wrc.right > parent_rc.right:
                raise RuntimeError(
                    f"{context}: button {lbl!r} overflows parent ({wrc.right} > {parent_rc.right})"
                )
            prev_right = wrc.right
    finally:
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(0, hdc)


def make_sample_pdf(exe: Path, tmp: Path) -> Path:
    img_path = tmp / "sample.png"
    Image.new("RGB", (320, 200), (40, 80, 120)).save(img_path)
    out = tmp / "made"
    subprocess.run(
        [str(exe), "--image", str(img_path), "--scale", "2", "--out", str(out), "--title", "LangTest"],
        check=True,
        capture_output=True,
    )
    return next(out.glob("*.pdf"))


def stage_exe_copy(exe: Path, dest_dir: Path, install_lang: str | None) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    exe_copy = dest_dir / "pandashot.exe"
    shutil.copy2(exe, exe_copy)
    wv = exe.parent / "WebView2Loader.dll"
    if wv.is_file():
        shutil.copy2(wv, dest_dir / "WebView2Loader.dll")
    if install_lang is not None:
        (dest_dir / "install-language.txt").write_text(install_lang, encoding="utf-8")
    return exe_copy


def main() -> int:
    print("=== WT10: Multi-language (EN/TR/FR), measured label fit, translated errors, and installer handoff ===")
    exe = wc.get_exe_path()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt10_") as tmp_name:
        tmp = Path(tmp_name)
        sample_pdf = make_sample_pdf(exe, tmp)
        cfg = tmp / "cfg"

        # 1. Default startup (en), live switching to tr & fr, real button width fit, translated errors, Save As dialog
        client = wc.AppClient(exe, cfg, tmp / "ctl1")
        client.start()
        try:
            ui = lambda: client.send({"action": "get_state"})["ui"]

            st0 = client.send({"action": "get_state"})
            if st0["state"]["settings"]["language"] != "en":
                raise RuntimeError(f"Expected default language 'en', got {st0['state']['settings']['language']!r}")

            client.send({"action": "open_toolbar"})
            wc.until("en toolbar", lambda: ui()["toolbar_visible"])
            measure_buttons_fit(int(ui()["toolbar_window_id"]), EXPECTED["en"]["toolbar"], "EN toolbar")
            client.send({"action": "close_toolbar"})

            client.send({"action": "show_preview", "pdf_path": str(sample_pdf)})
            wc.until("en preview", lambda: ui()["preview_visible"])
            measure_buttons_fit(int(ui()["preview_window_id"]), EXPECTED["en"]["preview"], "EN preview")

            # Invalid language must be refused cleanly
            bad = client.send({"action": "set_language", "language": "zz"})
            if bad.get("ok"):
                raise RuntimeError(f"Invalid language unexpectedly accepted: {bad}")

            # Live switch to Turkish and French
            for code in ("tr", "fr"):
                resp = client.send({"action": "set_language", "language": code})
                if not resp.get("ok") or resp["state"]["settings"]["language"] != code:
                    raise RuntimeError(f"set_language({code}) failed: {resp}")
                wc.until(f"{code} preview buttons", lambda c=code: ui()["preview_buttons"] == EXPECTED[c]["preview"])
                measure_buttons_fit(int(ui()["preview_window_id"]), EXPECTED[code]["preview"], f"{code.upper()} preview")

                client.send({"action": "open_toolbar"})
                wc.until(f"{code} toolbar buttons", lambda c=code: ui()["toolbar_buttons"] == EXPECTED[c]["toolbar"])
                measure_buttons_fit(int(ui()["toolbar_window_id"]), EXPECTED[code]["toolbar"], f"{code.upper()} toolbar")
                client.send({"action": "close_toolbar"})

                # Verify translated error messages (relative folder, bad shortcut, failed delete)
                rel_resp = client.send({"action": "set_output_folder", "path": "RelativeOnly"})
                if rel_resp.get("ok") or EXPECTED[code]["rel_err"] not in str(rel_resp.get("error", "")):
                    raise RuntimeError(f"{code} relative folder error not translated: {rel_resp}")

                sc_resp = client.send({"action": "set_shortcut", "shortcut": "7"})
                if sc_resp.get("ok") or EXPECTED[code]["sc_err"] not in str(sc_resp.get("error", "")):
                    raise RuntimeError(f"{code} shortcut error not translated: {sc_resp}")

                ghost = tmp / f"missing_{code}.pdf"
                client.send({"action": "show_preview", "pdf_path": str(ghost)})
                client.send({"action": "test_ui", "what": "delete_click"})
                wc.until(
                    f"{code} failed delete note",
                    lambda c=code: EXPECTED[c]["del_err"] in ui()["preview_note"],
                    timeout=5.0,
                )
                client.send({"action": "show_preview", "pdf_path": str(sample_pdf)})
                wc.until(f"{code} preview restored", lambda: ui()["preview_visible"])

                # Verify Save As dialog opens & cancels cleanly under localized title!
                client.send({"action": "test_ui", "what": "save_as_click"})
                wc.until(f"{code} save dialog open", lambda: ui()["save_panel_visible"])
                client.send({"action": "test_ui", "what": "save_as_cancel"})
                wc.until(f"{code} save dialog closed", lambda: not ui()["save_panel_visible"])
                print(f"Live switch to {code!r} (toolbar/preview fit, translated errors, Save As) PASS.")
        finally:
            client.quit()

        # 2. Verify 'fr' persisted across restart
        client2 = wc.AppClient(exe, cfg, tmp / "ctl2")
        client2.start()
        try:
            st2 = client2.send({"action": "get_state"})
            if st2["state"]["settings"]["language"] != "fr" or st2["ui"]["language"] != "fr":
                raise RuntimeError(f"Language 'fr' did not persist across restart: {st2}")
            client2.send({"action": "open_toolbar"})
            wc.until("fr toolbar persisted", lambda: client2.send({"action": "get_state"})["ui"]["toolbar_buttons"] == EXPECTED["fr"]["toolbar"])
            print("Language persistence across restart PASS.")
        finally:
            client2.quit()

        # 3. Verify install-language.txt handoff for fresh installs (tr and fr) & explicit settings override
        for inst_lang in ("tr", "fr"):
            inst_dir = tmp / f"inst_{inst_lang}"
            exe_copy = stage_exe_copy(exe, inst_dir, inst_lang)
            fresh_cfg = tmp / f"fresh_cfg_{inst_lang}"
            c_inst = wc.AppClient(exe_copy, fresh_cfg, tmp / f"ctl_inst_{inst_lang}")
            c_inst.start()
            try:
                st_i = c_inst.send({"action": "get_state"})
                if st_i["state"]["settings"]["language"] != inst_lang or st_i["ui"]["language"] != inst_lang:
                    raise RuntimeError(f"install-language.txt={inst_lang} was not picked up: {st_i}")
                c_inst.send({"action": "open_toolbar"})
                wc.until(
                    f"fresh {inst_lang} toolbar",
                    lambda il=inst_lang: c_inst.send({"action": "get_state"})["ui"]["toolbar_buttons"] == EXPECTED[il]["toolbar"],
                )
            finally:
                c_inst.quit()

            # Explicit settings.json choice must override install-language.txt
            override_cfg = tmp / f"override_cfg_{inst_lang}"
            override_cfg.mkdir(parents=True, exist_ok=True)
            (override_cfg / "settings.json").write_text(json.dumps({"language": "en"}), encoding="utf-8")
            c_ovr = wc.AppClient(exe_copy, override_cfg, tmp / f"ctl_ovr_{inst_lang}")
            c_ovr.start()
            try:
                st_o = c_ovr.send({"action": "get_state"})
                if st_o["state"]["settings"]["language"] != "en":
                    raise RuntimeError(f"Explicit settings.json language overridden by install-language.txt: {st_o}")
            finally:
                c_ovr.quit()
            print(f"Installer language handoff ({inst_lang!r}) & Settings override PASS.")

    print("PASS: WT10 Multi-language checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
