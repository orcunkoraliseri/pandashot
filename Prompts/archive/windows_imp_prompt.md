# IMP prompt: supervise the Windows milestone implementation

Use: open a fresh session with another LLM (Claude, Codex, DeepSeek, or OpenCode in Plan /
read-only mode) inside this repository on branch `windows-milestone`, and paste the prompt block
below verbatim. This prompt performs an independent, read-only build audit of the completed Windows
implementation, multi-language support (EN/TR/FR), French OCR, and Chrome `Ctrl+P` integration.

````text
Use the imp-supervisor-review skill (if installed; otherwise follow the report format below) to
perform an independent, read-only IMP build audit of the Windows milestone implementation on branch
`windows-milestone` of PandaShot.

ROLE AND TIMING
You are the independent, read-only IMP supervisor. Antigravity implemented and verified the Windows
desktop app, EN/TR/FR app & installer localization, EN+TR+FR static Tesseract OCR, and Chrome Ctrl+P
full web page saving on branch `windows-milestone`. Nothing has been committed, pushed, or merged
into `main`, and the live website (`index.html`) has not been touched. Do not flatter the build.
Hunt actively for real bugs, subtle Windows edge cases, macOS compile regressions, translation or
layout truncation issues, weak or false-green automated checks, privacy/network leaks, and license
or packaging mistakes.

PROJECT
PandaShot is a free, open-source (GPL-3.0) desktop screenshot tool whose output is a pixel-exact,
searchable PDF instead of an image. This milestone delivers Windows 10 (version 2004 / build 19041
or newer) and Windows 11 64-bit parity with the macOS app, plus English/Turkish/French UI language
support (chosen during installation or in Settings), English/Turkish/French on-device text
recognition, and Chrome Ctrl+P full web page saving.

READ (in order)
1. GLOSSARY.md
2. docs/plan/windows-milestone.md, docs/plan/windows-t00-results.md, docs/plan/windows-owner-checklist.md
3. Prompts/manager_prompt_RESUME.md
4. Build & packaging config:
   - src-tauri/Cargo.toml, src-tauri/tauri.conf.json, src-tauri/tauri.windows.conf.json
   - src-tauri/nsis/hooks.nsh
   - scripts/build-tesseract-windows.ps1, scripts/build-tesseract.sh, scripts/build-web.mjs,
     scripts/build-windows.ps1, scripts/package-windows.ps1
5. Core & Windows implementation:
   - src-tauri/src/i18n.rs, src-tauri/src/settings.rs, src-tauri/src/naming.rs,
     src-tauri/src/hotkey.rs, src-tauri/src/ui_state.rs, src-tauri/src/ocr/tesseract.rs,
     src-tauri/src/export.rs, src-tauri/src/page_host.rs, src-tauri/src/cli.rs,
     src-tauri/src/main.rs, src-tauri/src/lib.rs
   - src-tauri/src/capture/mod.rs, src-tauri/src/capture/windows.rs
   - src-tauri/src/platform/mod.rs, src-tauri/src/platform/windows/mod.rs,
     src-tauri/src/platform/windows/export_image.rs, src-tauri/src/platform/windows/page_check.rs,
     src-tauri/src/platform/windows/ui_panels.rs
   - src/settings.html, src/main.js, src/styles.css
6. Automated checks & docs:
   - checks/run.ps1, checks/win_client.py, checks/win_t00_trial.py .. checks/win_t10_i18n.py
   - checks/webpage/run.mjs, extension/shortcut.js, extension/background.js
   - README.md, THIRD_PARTY.md, .gitignore
7. Read-only git checks: `git status`, `git diff main -- index.html`, `git diff main --stat`

RED LINES
- Read only. Do NOT edit, install, build, commit, push, or delete anything.
- Do NOT open, read, describe, or upload any private sample files (e.g. `PandaShot_private_samples/`
  or `samples-private/` if present).
- Do not include personal details in your report.
- Verify Windows/Tauri/NSIS/Tesseract API claims against public documentation when unsure, and cite
  the source; send no project code to external websites.

OWNER DECISIONS (do not reopen unless a technical defect makes one impossible)
- No administrator privileges required for building, testing, or installing (`installMode: currentUser`).
- Target OS: Windows 10 (version 2004 / build 19041+) and Windows 11, 64-bit.
- Default Windows shortcut: `Ctrl+Alt+7` (owner explicitly confirmed despite AltGr = Ctrl+Alt on
  Turkish/French keyboards; changeable in Settings).
- Delivery: unsigned per-user NSIS installer (`dist-release/PandaShot-Setup.exe`) plus portable zip
  (`dist-release/PandaShot-Windows-Portable.zip`); SmartScreen warning acknowledged.
- App languages: English, Turkish, and French, selectable during Windows installation and switchable
  anytime in Settings, with English/Turkish/French on-device OCR.
- `main` and `index.html` must remain untouched until after real manual install testing.

FACTS OBSERVED ON THE WINDOWS BUILD PC (2026-12-28)
- Windows 11 Enterprise Build 26200, 64-bit (`IsAdmin = False`), single 1920 x 1200 SDR display at
  150% scaling (`AICCP_V1_TPLCD_41C6_SDR.icm`), OneDrive-redirected Documents folder.
- Toolchain: Rust 1.100.1 (`x86_64-pc-windows-gnu`), portable WinLibs MinGW-w64, Node v26.15.0,
  Python 3.12.10, WebView2 159.0.4402.78, Google Chrome.
- Automated results claimed passing on this PC: `cargo test` 33/33, `WT00`–`WT10` (including full
  `WT08` packaged audit and `WT09` Chrome Ctrl+P).
- NOT TESTED on real hardware:
  - Second monitor and mixed-DPI multi-monitor capture (unit-tested only).
  - HDR displays.
  - Real Windows 10 (build 19041) machine (especially `IsBorderRequired` guard and WinRT APIs).
  - Real macOS compilation after the shared Rust/i18n/OCR edits.
  - Real interactive GUI click-through of the NSIS language dropdown and post-install launch.

QUESTIONS YOU MUST ANSWER
1. Pixel exactness & capture (`capture/windows.rs`, `WT00`/`WT04`/`WT05`): does the WGC + D3D11
   staging readback + `GetICMProfileW` implementation truly guarantee lossless, cursor-free,
   border-free, colour-accurate PDFs on Windows 10 2004+ and Windows 11? Check `IsBorderRequired`
   OS-version guarding, multi-monitor negative coordinates, mixed-DPI cropping, and whether
   `pattern_window` covering `Shell_TrayWnd` (`topmost=True`) hides any real capture bug.
2. Own-window exclusion & Win32 UI thread safety (`platform/windows/ui_panels.rs`): audit every
   `with_ui_state` (`RefCell::borrow_mut`) borrow against synchronous Win32 window messages, GDI
   handle leaks (`CreateFontW`, `CreateSolidBrush`, `CreateDIBSection`), focus-stealing regressions,
   and `WDA_EXCLUDEFROMCAPTURE` coverage on every window (including Settings WebView2 and Save As).
3. Windows file safety & naming (`naming.rs`, `settings.rs`): check reserved device names (`CON`,
   `NUL`, `COM1`, trailing dots/spaces, case-only renames, `ReplaceFileW`, `SHGetKnownFolderPath`
   with OneDrive-redirected Documents, and `unsaved/` recovery) for data-loss or overwrite bugs.
4. Multilingual OCR trade-off (`ocr/tesseract.rs`, `scripts/build-tesseract*.ps1/.sh`): audit the
   empirically chosen language-prioritized `-l` order (`eng+tur+fra` for EN/TR vs `fra+eng+tur` for
   FR), `CREATE_NO_WINDOW`, 20s kill behavior on Windows, and SHA-256 verification of all downloads.
   Does `eng+tur+fra` in English UI hurt French users who keep the UI in English? Is there a real
   regression risk on macOS `T03a`/`T03b`?
5. Installer language selector & handoff (`tauri.windows.conf.json`, `nsis/hooks.nsh`, `i18n.rs`,
   `settings.rs`): check `MUI_LANGDLL_ALWAYSSHOW`, `$LANGUAGE` numeric LCID checks (`1055`/`1036`),
   `$INSTDIR\install-language.txt` read/write/uninstall lifecycle, and upgrade behavior when an
   existing `settings.json` already exists vs fresh install vs portable zip.
6. EN/TR/FR translations & native Win32 layout (`i18n.rs`, `ui_panels.rs`, `src/main.js`, `lib.rs`):
   check for untranslated strings (e.g., error messages, Save As image copy warnings, tray tooltip,
   HTML placeholders, macOS native panels vs Settings), awkward Turkish/French phrasing, or button
   text clipping at 100%, 125%, 150%, and 200% DPI scaling.
7. Licensing & bundled DLLs (`THIRD_PARTY.md`, `package-windows.ps1`, `tauri.windows.conf.json`):
   verify GPL-3.0 compatibility of every crate and bundled binary (`tesseract.exe`, `eng/tur/fra`
   `tessdata_fast` 4.1.0, `WebView2Loader.dll` BSD-3-Clause, `windows` crate). Check whether any
   MinGW runtime DLL or unexpected artifact could slip into the NSIS installer or portable zip.
8. Chrome `Ctrl+P` on Windows (`page_host.rs`, `platform/windows/page_check.rs`, `checks/webpage/run.mjs`):
   audit `HKCU\Software\Google\Chrome\NativeMessagingHosts` registration, `windows_subsystem = "windows"`
   stdio piping with Chrome, `Windows.Data.Pdf` visual diffing, and the pure-Rust PDF content-stream
   + `/ToUnicode` parser in `page_check.rs` (e.g. Form XObjects, compressed object streams, incremental
   updates, multi-byte CMaps).
9. macOS non-regression audit: inspect EVERY shared file edited on branch `windows-milestone`
   (`Cargo.toml`, `lib.rs`, `cli.rs`, `export.rs`, `naming.rs`, `settings.rs`, `hotkey.rs`,
   `ui_state.rs`, `ocr/tesseract.rs`, `page_host.rs`, `platform/mod.rs`, `tauri.conf.json`,
   `package.json`, `src/*`). Will `cargo build` and `cargo test` still compile and pass cleanly on
   macOS 13+? Are there any `#[cfg]` mistakes, unused warnings, or broken macOS scripts/checks?
10. Weak checks / false-green audit (`checks/win_*.py`): for `WT00` through `WT10`, name concrete
    ways a check could pass while the real app is broken, or state none found.
11. Privacy, security & no-network audit: confirm zero outbound network calls in app code, safe
    single-instance IPC (no local TCP sockets), safe `SHFileOperationW` Recycle Bin deletion (check
    long paths, double-NUL termination, spaces/Unicode), and no leaked secrets or private samples.
12. Release readiness before touching `main` / `index.html`: list exact blockers (if any) before
    merging, tagging a combined macOS + Windows GitHub release (preserving `PandaShot.dmg`!), and
    updating the website.

REPORT FORMAT
Use a Short Numbered Checklist with an overall verdict of **GREEN**, **AMBER**, or **RED**:
- **GREEN:** Ready for owner manual testing (`docs/plan/windows-owner-checklist.md`) and commit.
- **AMBER:** Core architecture is solid; fix the listed P0/P1 items first, then proceed.
- **RED:** A core correctness, security, licensing, or macOS-breakage defect requires rework.

Include:
1. Verdict (**GREEN** / **AMBER** / **RED**) and a 2-sentence executive summary.
2. At most 12 findings, ranked **P0** (must fix before release), **P1** (should fix now), **P2**
   (nice to fix / follow-up). Every finding MUST cite exact file path and line numbers, state what
   goes wrong in practice, and give the smallest concrete fix + how to verify it.
3. Concise answers to Questions 1–12 (max 2 sentences each, linking to finding numbers).
4. Anything that could not be verified in read-only mode on this machine.
5. A compact, copy-pasteable **Fix Handoff Prompt** (only if verdict is AMBER or RED) listing the
   exact approved fixes to hand back to the executor agent.
````

## After the IMP review

- **GREEN:** Run `docs/plan/windows-owner-checklist.md` by hand, then decide when to commit, push,
  and publish a combined Mac + Windows release (keeping `PandaShot.dmg` in the release).
- **AMBER:** Review the P0/P1 findings, hand the Fix Handoff Prompt back to Antigravity, re-run the
  affected checks, and re-package.
- **RED:** Re-open planning before releasing.
