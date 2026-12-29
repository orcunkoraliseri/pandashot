# Windows milestone: plan

Status: automated checks and initial owner install passed on branch `windows-milestone` (committed & pushed); Windows download public since 2026-12-29 (release `v0.1.0` and https://pandashot.app; only `index.html` changed on `main`). Updated Windows files (store add-on, 12 px button limit) public since 2026-12-29, all code on `main`. Remaining manual owner checks pending.
Terms are defined in `GLOSSARY.md`.

## Goal of this milestone

A Windows 10 (version 2004 / build 19041 or newer) and Windows 11 64-bit desktop app with full
parity to the macOS PandaShot app: Area Shot, Screen Shot, exact lossless searchable PDFs
(English, Turkish, and French on-device OCR), full English/Turkish/French app and installer
language support, floating Shot Button, compact toolbar, global shortcut, post-Shot preview
(Open, Save, Save As in PDF/PNG/JPEG/TIFF, Rename, Copy file, Delete to Recycle Bin), Settings
and `unsaved/` recovery, per-user NSIS installer plus portable zip, and Chrome `Ctrl+P` full web
page saving.

## Owner decisions (2026-12-27)

1. **No administrator access:** all build tools, caches, Python check tools, and the user installer
   operate strictly in user-writable folders (`%LOCALAPPDATA%` / `%USERPROFILE%`).
2. **Scope:** full desktop app first (`WT00`–`WT08`), then Chrome `Ctrl+P` full-page saving
   (`WT09`) in the same round.
3. **Supported Windows versions:** Windows 10 (version 2004 / build 19041 or newer) and Windows 11,
   64-bit.
4. **Default keyboard shortcut:** `Ctrl+Alt+7` (owner explicitly confirmed even with the Windows
   `AltGr` = `Ctrl+Alt` caveat on Turkish/French keyboards; changeable in Settings).
5. **Delivery format:** per-user NSIS installer (`PandaShot-Setup.exe`, no administrator rights
   needed) plus a portable zip (`PandaShot-Windows-Portable.zip`). Unsigned for now (Windows
   SmartScreen will warn new users until a paid signing certificate is added).
6. **Live website:** keep `index.html` and `main` completely untouched until after a real install
   test on Windows.
7. **Display test scope:** verify exact pixels on this PC's single 1920 x 1200 SDR screen at 150%
   scaling (`AICCP_V1_TPLCD_41C6_SDR.icm`), cover multi-monitor and mixed-scaling logic with unit
   tests, and honestly mark second monitor and HDR as NOT TESTED on real hardware.
8. **Git rules:** work on branch `windows-milestone`, commit email
   `31666573+orcunkoraliseri@users.noreply.github.com`, never commit or push without owner approval.

## Facts about this Windows PC

- Windows 11 Enterprise, Build 26200, 64-bit (`IsAdmin = False`).
- Single display: 1920 x 1200 physical pixels at 150% scaling (144 DPI, 1280 x 800 logical), SDR
  profile `C:\windows\system32\spool\drivers\color\AICCP_V1_TPLCD_41C6_SDR.icm`.
- Installed: Rust `1.100.1` (`x86_64-pc-windows-gnu`), Git, Node `v26.15.0`, Python `3.12.10`,
  WebView2 `159.0.4402.78`, Google Chrome.
- OneDrive-redirected Documents folder (non-default user path).
  Large build caches (`CARGO_TARGET_DIR`, portable MinGW tools, Tesseract build work, Python venv)
  live under `%LOCALAPPDATA%` outside OneDrive.

## Technical choices

- **Capture (`WindowsCaptureBackend`):** Windows Graphics Capture (WGC) via `windows` crate
  (`GraphicsCaptureItem::CreateForMonitor`, D3D11 staging readback, `IsCursorCaptureEnabled(false)`,
  `IsBorderRequired(false)` guarded for Windows 11+), `SetProcessDpiAwarenessContext(PerMonitorV2)`,
  per-monitor ICC via `CreateDCW` + `GetICMProfileW`.
- **Own-window exclusion:** `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)` applied to
  every PandaShot window (Shot Button, Toolbar, Preview, Area Overlay, Test Panel, Settings).
- **Native floating UI:** dedicated STA Win32 UI thread (`WS_EX_TOPMOST | WS_EX_TOOLWINDOW |
  WS_EX_NOACTIVATE`) with `WM_MOUSEACTIVATE -> MA_NOACTIVATE`, Win32 `RegisterHotKey`, native
  `IFileSaveDialog` / `IFileOpenDialog`, `CF_HDROP` clipboard file copy, and Recycle Bin deletion
  via `SHFileOperationW` (`FOF_ALLOWUNDO`).
- **Image export (Save As PNG/JPEG/TIFF):** exact `/Im0` RGB + ICC + DPI extraction from PandaShot
  PDFs (with `Windows.Data.Pdf` fallback for real-text web PDFs), encoded via Windows Imaging
  Component (`WIC`).
- **Text recognition:** static `tesseract.exe` built from the exact same pinned sources and SHA-256
  checksums as macOS (`zlib 1.3.1`, `libpng 1.6.44`, `leptonica 1.85.0`, `tesseract 5.5.0`,
  `tessdata_fast 4.1.0` `eng` + `tur` + `fra`), spawned with `CREATE_NO_WINDOW`. Uses language-prioritized
  single-pass `-l` ordering (`eng+tur+fra` for EN/TR; `fra+eng+tur` for FR) so all three languages
  hit >= 98% accuracy at ~1.0s full-screen speed.
- **Multi-language UI & installer:** shared `i18n.rs` (EN/TR/FR) across tray menu, toolbar,
  preview, Save As dialog, Turn-Off/Error dialogs, and Settings; NSIS `displayLanguageSelector`
  with `English`/`Turkish`/`French` + `nsis/hooks.nsh` handing off `install-language.txt` on first run.
- **Single-instance reopen:** Windows named mutex + `FindWindowW`/`PostMessageW` (no sockets).
- **Chrome `Ctrl+P`:** native messaging host registered under
  `HKCU\Software\Google\Chrome\NativeMessagingHosts\org.pandashot.desktop`, visual check via
  `Windows.Data.Pdf`, text-position check via pure-Rust PDF content-stream + `/ToUnicode` reader.

---

# Tickets

Order: WT00, WT01, WT02, WT03a, WT03b, WT04, WT05, WT06a, WT06b, WT07a, WT07b, WT07c, WT08, WT09, WT10, WT11, WT12.

### WT00: Trial of risky Windows parts
Status: done
Delivers: `scripts/build-tesseract-windows.ps1`, static `tesseract.exe` (0 MinGW/third-party DLLs),
Tauri 2 + `windows` crate compile check on `x86_64-pc-windows-gnu`, WGC 0-diff capture + 150% DPI +
ICC + `WDA_EXCLUDEFROMCAPTURE` + `WS_EX_NOACTIVATE` trial, recorded in `docs/plan/windows-t00-results.md`.

### WT01: Windows app starts in system tray
Status: automated checks passed, owner test pending
Delivers: Tauri 2 Windows build with high-contrast light/dark tray icons (`tray-win-idle.png`,
`tray-win-busy.png`), no initial window, single-place branding verified by rebrand copy test,
`cargo test` passes (43/43).

### WT02: Exact PDF from image and Windows-safe naming
Status: done
Delivers: Windows `naming.rs` (forbidden chars, reserved names `CON`/`NUL`/`COM1`, trailing dots,
case-only rename, `ReplaceFileW` with backup path & 1175/1176/1177 recovery, `GetLocalTime`) and
`checks/win_t02_pdf.py` (8 fixtures + negative self-tests + 15/15 Windows naming table).

### WT03a: Bundled static Tesseract OCR on Windows
Status: done
Delivers: Windows `tesseract.rs` path resolution + `CREATE_NO_WINDOW` + language-prioritized
`eng+tur+fra` / `fra+eng+tur`, `checks/win_t03a_ocr.py` (DLL audit, 98–100% EN/TR/FR accuracy
dark & light, all Turkish & French letters, box accuracy, 1.07s full-screen bench, 20s timeout kill).

### WT03b: Searchable PDF on Windows
Status: done
Delivers: `checks/win_t03b_searchable_pdf.py` (`pypdfium2` EN+TR and FR text & boxes 0.000 pt max
error, `3 Tr`, 0 render diffs, missing-tessdata and timeout fallbacks).

### WT04: Screen Shot start to finish on Windows
Status: automated checks passed, owner test pending
Delivers: `WindowsCaptureBackend` (WGC + 150% DPI + ICC + frontmost title + exclusion) and
`checks/win_t04_screenshot.py` (0-diff pattern test, visible excluded test window + negative test,
title, missing folder, unwritable `icacls` folder -> `unsaved/`).

### WT05: Area Shot on Windows
Status: automated checks passed, owner test pending
Delivers: Win32 Area selection overlay and `checks/win_t05_areashot.py` (center/edge/odd pixel crops
with 0 diffs at 150% DPI, drag unit tests).

### WT06a: Floating Shot Button on Windows
Status: automated checks passed, owner visual check passed (remaining drag/full-screen checks pending)
Delivers: Win32 floating Shot Button (topmost, non-activating, draggable, right-click turn off,
full-bleed rounded squircle icon with premultiplied area-average downscaling and soft Gaussian
drop shadow verified by unit tests) and `checks/win_t06a_shot_button.py`.

### WT06b: Toolbar and `Ctrl+Alt+7` shortcut on Windows
Status: automated checks passed, owner test pending
Delivers: Win32 compact toolbar (Area + Screen only), `RegisterHotKey` conflict detection, Enter/Esc
handling, and `checks/win_t06b_toolbar_shortcut.py`.

### WT07a: Post-Shot preview on Windows
Status: automated checks passed, owner test pending
Delivers: Win32 preview panel (DPI-aware area-average preview thumbnail + `HALFTONE` GDI blitting,
Open, Save, Save As, Rename with Esc cancel & failure note, Copy `CF_HDROP` with failure note,
Delete to Recycle Bin with `FOF_WANTNUKEWARNING` & UNC mapping, 6s timer with child-button hover
polling, `WM_DPICHANGED` & re-layout on show) and `checks/win_t07a_preview.py` (real mouse
movement onto `Save` button & off, Esc cancel, locked clipboard/file failure checks).

### WT07b: Settings and folder recovery on Windows
Status: automated checks passed, owner test pending
Delivers: Windows Settings window (`OneDrive` Documents default, `%APPDATA%` config, platform-aware
labels, folder picker, recovery) and `checks/win_t07b_settings_recovery.py`.

### WT07c: Save As formats and reopening on Windows
Status: automated checks passed, owner test pending
Delivers: WIC PNG/JPEG/TIFF export, format dropdown + persistence, single-instance reopen to
Settings, and `checks/win_t07c_formats.py`.

### WT08: Per-user NSIS installer, portable zip, and full release audit
Status: automated checks passed, real interactive install confirmed by owner (remaining checklist items pending)
Latest run (2026-12-29, current public files, SHA-256 `ef810ab3…` and `44fd7792…`): full `WT08` passed. The owner's
installed copy was also removed while running and put back with the same installer; settings were kept. The hashes and
install notes below are for the older 2026-12-28 build.
Delivers: `scripts/build-windows.ps1`, `scripts/package-windows.ps1`,
`dist-release/PandaShot-Setup.exe` (11.03 MB, SHA-256 `885f9fac35e7e147f956840fe796d5223a017ac8d3f8e97a62bce9714d181631`),
`dist-release/PandaShot-Windows-Portable.zip` (14.84 MB, SHA-256 `887a4d8a8dea97aa066420a7be4896d4e1a42bcfd2a2c6d583519617abf9aa3a`),
and `checks/win_t08_release.py` (existing-install guard + cleanliness + negative PDF test +
no-network audit + bundled `LICENSE` & `THIRD_PARTY.md` checks + silent per-user NSIS install &
live run + Chrome host ownership-checked uninstall cleanup + `WT02`–`WT07c` + `WT10` against the
packaged portable app). Owner interactively installed `PandaShot-Setup.exe` (Turkish language)
and confirmed the rounded Shot Button works; automated checks `WT01`–`WT06a`, `WT07b`, `WT09`, and
a dark-background Turkish + French searchable PDF check passed directly against the installed
binary (`WT07a`, `WT07c`, `WT10` passed on the code-identical release binary without
`install-language.txt`; `WT06b` and `WT08` skipped while the installed app was running).

### WT09: Chrome `Ctrl+P` full web page saving on Windows
Status: automated checks passed, owner test pending
Delivers: Windows HKCU registry registration in `page_host.rs`, `Windows.Data.Pdf` white-composited
visual comparison + pure-Rust per-word PDF font-width/position verification + updated rescued score,
cross-platform `checks/webpage/run.mjs` (reports fallback status), and `checks/win_t09_webpage.py`
(fails on picture fallback; `long.html` 78 KB / 1,273 searchable chars, `inner.html` 31 KB / 501
searchable chars, both sharp real-text PDFs with zero fallback, plus direct positive & negative tests).

### WT11: Real mouse and keyboard over full-screen Chrome (added 2026-12-29)

Status: automated check passed, owner test pending

`checks/win_t11_fullscreen_input.py`: over F11 Chrome with a temporary profile, the Shot Button stays
on top, typing works, Ctrl+Alt+7, Enter and Esc work, a plain click cancels, and Area Shot drags in
all four directions give 0 pixel differences.

### WT12: Store add-on ID and Shot Button slips (added 2026-12-29)

Status: automated check passed on the portable copy. On the installed copy only the add-on ID part was checked, and it
passed; the slip part was not run there.

`checks/win_t12_store_addon_and_slip.py`: the app answers both Chrome add-on IDs and writes both in its
Chrome file; small slips on the Shot Button open the menu and longer moves drag it.

### WT10: Multi-language UI (EN/TR/FR) and Windows installer language selector
Status: automated checks passed, owner test pending
Delivers: `src-tauri/src/i18n.rs`, `src-tauri/nsis/hooks.nsh`, NSIS `displayLanguageSelector` for
English/Turkish/French, Settings language switcher, live tray/toolbar/preview/dialog/error
localization, `install-language.txt` handoff, and `checks/win_t10_i18n.py` (real GDI label width
fit measurements in EN/TR/FR + translated error assertions).
