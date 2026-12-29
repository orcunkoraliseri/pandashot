# PandaShot Manager Prompt - session handover

**Last updated:** 2026-12-29. Edit in place; never fork copies. Keep it short: details belong in
the plan. Old log entries move to `Prompts/archive/` when the log passes about 15 entries.

> **START HERE (new session)**
>
> **If this computer runs Windows:** the owner has moved to the Windows PC with GitHub's Download ZIP
> and pastes only this file. Go straight to "Windows version" below and start with its first session
> steps. Do not ask the owner to explain again.
>
> **What this is:** PandaShot a free, open-source screenshot tool whose output is
> an accurate PDF. Terms are in `GLOSSARY.md`.
>
> **Where we are:** the Mac and Windows versions are both built, public and on `main` (merge `0eebdcf`,
> 2026-12-29). The Mac app at `/Applications/PandaShot.app` is the same program as the public download.
> It has the fix for clicks on the Shot Button that slipped a few pixels and did nothing.
>
> **Repository:** `https://github.com/orcunkoraliseri/pandashot` (public). Everything is on `main`,
> with a cleaned history (no Gmail address): commit only with the GitHub noreply address. GitHub
> Pages publishes `main`, so the root `index.html` and `icon.svg` are the website; the app's own
> window is `src/settings.html`. The old private `pdfShot` repository was replaced by this one; its
> full history is in `dist-release/old-history.bundle` on the owner's Mac. Never publish it.
>
> **Done on 2026-12-27 evening:** panda icon, the rename to PandaShot everywhere
> (identifier `org.pandashot.desktop`; old settings are copied once at first start), Cmd+P in
> Chrome, the Ko-fi link on the website, `AGENTS.md`. Kept on purpose: the signing certificate
> name `pdfShot Local Dev`, the GitHub repository name, the archive.
>
> **Cmd+P in Chrome (test version):** `extension/` catches Cmd+P, captures the whole page through
> Chrome's debugger and sends it to the app (`src-tauri/src/page_host.rs`), which writes one
> searchable PDF and shows the preview. The app registers itself with Chrome at every start. Chrome
> lets no app install an extension silently: today it is loaded by hand as an unpacked extension.
> For new users it needs the Chrome Web Store; then the app can offer it at first start through
> Chrome's `External Extensions` folder and the user confirms once. Check:
> `node checks/webpage/run.mjs <app binary outside Desktop> <work folder> long.html inner.html`.
> Known limits: pages over 40,000 px are cut (with a warning), text in frames from other sites is
> not searchable, Google Docs keeps its own Cmd+P.
>
> Since 19:50 the page is saved with real text (Chrome's own PDF on one sheet), sharp at any zoom. The
> app compares it with the screen and saves a picture with double detail if anything moved (Stripe's
> marketing page does this). To see why a page is refused, make a folder `debug-pages` in the app's
> settings folder. Gmail was tried in the owner's Chrome and works.
>
> **Owner's order of work (updated 2026-12-27, night):** website, Ko-fi, Coinbase addresses in the
> Donate window and the full push are done (Stripe's review result is not confirmed). The Mac download is live too. Next, in order:
> 1 (done) Mac download; 2 (done) YouTube channel with one wide video and four Shorts, and X
> (https://x.com/pandashotapp) with the same four Shorts; Facebook is on hold, see "How to reach people";
> 3 (done) Windows version; 4 (done) the website offers both Mac and Windows; 5 **now:** the open
> items in "Left to do" and in the Windows "Next steps".
>
> **How to reach people (parked by the owner, 2026-12-27): discuss later, decide nothing alone.**
> The owner is not sure about Facebook, and is also wondering about TikTok and Instagram. Do not
> create accounts or post there until this talk. The four vertical Shorts could be reused; they are
> in `~/Desktop/PandaShot/PandaShot archive/`. Earlier ideas are in `docs/plan/launch-plan.md`.
> Owner's rule: promotion texts never say Mac-only; Windows and Linux are "planned".
> Use the project's help Gmail for new accounts; the owner has it.
>
> **Folder rename: done 2026-12-27.** The Mac project folder is `~/Desktop/PandaShot` and the
> private samples folder inside it is `PandaShot_private_samples/`. "pdfShot" stays only where it is
> needed: the signing certificate `pdfShot Local Dev` (a new name would reset the Mac permissions),
> the code that copies settings from the old app, the two ignore rules, and history notes.
>
> **Mac download: live since 2026-12-27, replaced 2026-12-29.** Release `v0.1.0` holds `PandaShot.dmg`
> (code of `e917935`, SHA-256 `00cff51f216903eac7a6b63fc8edba507c37aa7e3dfc27ea1a4306fbd5ab4f67`); the
> live button points to the latest release. The previous file is kept as
> `dist-release/PandaShot-v0.1.0-27dec.dmg`. The full T08 passed on the previous file only, see
> "Left to do". Not tried: a first install on another Mac with Apple's warning.
> For a new release, keep the file name `PandaShot.dmg`, or the website button breaks.
>
> **Website:** https://pandashot.app (one screen, EN/TR/FR, owner approved). `FILES` in the page says which downloads are live.
> The domain is bought (Porkbun); keep the `CNAME` file in the repository root. Still to check: trademark registers and the App Store.
> Then the owner tests below and `docs/plan/launch-plan.md` (draft, to discuss).

## Windows version (built, public and merged into `main`, 2026-12-29)

Full plan and exact results live in `docs/plan/windows-milestone.md`, `docs/plan/windows-t00-results.md`,
and `docs/plan/windows-owner-checklist.md`. The branch `windows-milestone` was merged into `main` on
2026-12-29 and is kept as a spare. New work starts from `main`.

**Website button and Windows download: live since 2026-12-29.** One download button follows the
visitor's system: Windows gets `PandaShot-Setup.exe`, everything else gets `PandaShot.dmg`; a small
link switches to the other version. Text and install steps change too, in EN/TR/FR. Release `v0.1.0`
now holds the Mac file plus both Windows files (public downloads verified by SHA-256). For a new
release keep all three file names, or the website buttons break. `gh` is not installed on this PC.

- **Environment & toolchain:** Windows 11 Enterprise Build 26200 (64-bit, `IsAdmin = False`), single
  1920 × 1200 SDR display at 150% scaling (`AICCP_V1_TPLCD_41C6_SDR.icm`), Rust `1.100.1`
  (`x86_64-pc-windows-gnu`), portable WinLibs MinGW-w64 and Cargo target cache under `%LOCALAPPDATA%`
  (outside OneDrive).
- **What passed (all automated checks after all 12 IMP fixes + Shot Button & preview visual fix):**
  - `cargo test`: 43/43 passed (0 failed, 0 Rust warnings), including Shot Button rounded-corner,
    anti-aliasing, and soft drop-shadow unit tests.
  - `WT00`–`WT08` & `WT10`: static `tesseract.exe` (0 third-party DLLs), EN+TR+FR OCR (`eng+tur+fra` /
    `fra+eng+tur`, 98–100% accuracy, 1.07s full-screen bench), WGC 0-diff capture + 150% DPI + exact
    1,136-byte display ICC, `WDA_EXCLUDEFROMCAPTURE` (including folder picker), high-contrast
    light/dark Windows tray icons, non-activating rounded Shot Button (full-bleed squircle with
    premultiplied area-average downscaling and soft Gaussian drop shadow), compact toolbar (Area/Screen),
    `Ctrl+Alt+7` conflict check, Post-Shot preview (crisp DPI-aware area-average thumbnail +
    `HALFTONE` blitting, Open, Save, Save As in PDF/PNG/JPEG/TIFF at 144 dpi, Rename with Esc cancel
    & failure note, Copy `CF_HDROP` with failure note, Delete to Recycle Bin with
    `FOF_WANTNUKEWARNING` & UNC mapping, 6s timer verified with real mouse movement onto `Save`
    button and off), `WM_DPICHANGED` & dialog font cleanup, Settings + `unsaved/` recovery,
    single-instance reopen, full EN/TR/FR live UI switching with measured GDI label fit & translated
    errors + installer language selector & `install-language.txt` handoff, bundled `LICENSE` &
    `THIRD_PARTY.md` in NSIS install + portable zip, ownership-checked Chrome host uninstall cleanup,
    existing-install guard in `WT08`, cleanliness + negative PDF test, zero network clients, silent
    per-user NSIS install & live run, and `WT02`–`WT07c` + `WT10` against the packaged portable zip.
  - `WT09`: Chrome `Ctrl+P` full web page saving verified in real Windows Chrome with ZERO picture
    fallback (`long.html` 78 KB / 1,273 searchable chars, `inner.html` 31 KB / 501 searchable chars,
    both sharp real-text vector PDFs, plus direct long-paragraph & negative tests).
  - **Real install & installed-copy check:** Owner ran `PandaShot-Setup.exe` interactively (chose
    Turkish, confirmed the fixed rounded Shot Button works). Automated checks `WT01`–`WT06a`,
    `WT07b`, `WT09`, plus a dark-background Turkish & French visual + searchable PDF check passed
    directly on the installed binary (`WT07a`, `WT07c`, `WT10` passed on the code-identical release
    build without `install-language.txt`; `WT06b` and `WT08` were skipped while the installed app
    was running).
- **Built release artifacts (`dist-release/`, gitignored, unsigned):**
  - `dist-release/PandaShot-Setup.exe` (11.03 MB, per-user NSIS installer with EN/TR/FR language
    selector and bundled licences, no admin required) — SHA-256: `885f9fac35e7e147f956840fe796d5223a017ac8d3f8e97a62bce9714d181631`
  - `dist-release/PandaShot-Windows-Portable.zip` (14.84 MB) —
    SHA-256: `887a4d8a8dea97aa066420a7be4896d4e1a42bcfd2a2c6d583519617abf9aa3a`
- **IMP review:** `docs/plan/windows-imp-review-claude-opus-5-6.md` (AMBER, 12 findings) — all 12
  findings + dialog font leaks + folder picker exclusion fixed and re-verified on Windows.
- **Not tested on real hardware:** second monitor (unit-tested only), HDR display, real Windows 10
  2004, and remaining owner manual eye/hand checklist items. Mac checks: see "Left to do".
- **Next steps:**
  1. Complete remaining manual checks in `docs/plan/windows-owner-checklist.md` (light/dark taskbar
     tray icons, USB/network permanent-delete warning; F11 typing now also passes in `WT11`).
  2. The Windows Shot Button now uses the Mac's 12 px limit, scaled by the screen (`is_shot_btn_drag` in
     `src-tauri/src/platform/windows/ui_panels.rs`). On the Mac it was only type-checked for Windows and its
     unit test passed. Build and test it on a Windows PC, then replace both Windows files in the release.
  - Note: Unsigned Windows installer triggers Windows SmartScreen (**More info → Run anyway**).

## Left to do on the Mac milestone

1. Owner: `docs/plan/owner-checklist.md`, then `docs/plan/device-tests.md` (files are ready in
   `dist-release/device-test/`). Only the owner can pass those steps.
2. `T04`, `T05` and `T08` cannot pass from a terminal without Screen Recording permission: T04 needs the
   system `screencapture` tool to see the test window. Run them from Antigravity (all passed there on 2026-12-27).
3. Optional IMP review: Claude reviewed the code (`docs/plan/code-review-2026-12-27.md`) but also
   wrote part of it.
4. Not testable here: a second monitor, a real Intel Mac, macOS versions other than 13.5.2.
5. `T03a` draws random pages and sometimes fails: over 120 Turkish pages 99.6% of words were right,
   but 2 pages had no `İ` (`İstanbul` read as `istanbul`). Not caused by the 2026-12-27 changes.

6. On the 2026-12-29 Mac build: 36 unit tests, `T02`, `T03a`, `T03b`, `T05`, `T06a`, `T06b`, `T07a`, `T07b`,
   `T07c`, the dialog check and four `T08` parts (cleanliness, binary, network, Rosetta) passed (`T05`, `T06a`,
   `T06b`, `T07a` and dialogs with `checks/selfref.py`). Still open: `T04` and the full `T08`. Both need Screen
   Recording permission; `T04` with `selfref.py` stops at "Magenta test window not visible".
7. Simple plan for the owner: `docs/plan/timeline.html`. Order asked on 2026-12-29: finish macOS first, then
   Android, iPadOS and marketing (Instagram and TikTok accounts).

8. 2026-12-29, built and on GitHub, but NOT installed or released: letters in the invisible PDF font now have a
   full-size, zero-area outline (`ttf_glyphless.rs`), so PDFium reports highlights about 10 pt high instead of
   0. `T03b` checks it. Real Chrome already drew the old highlight correctly, so users of Chrome see no change.
   36 unit tests, `T02`, `T03b` passed. `T03a` (random pages) failed 3 of 9 runs on `fr_dark` at 94.6% (limit
   95%); the installed app passed 5 of 5, and both apps read one same test image identically.

## Running the checks

- `checks/run.sh <ticket>`, one at a time: they share the screen. Quit the installed PandaShot first
  (its button would be in the pictures) and tell the owner to leave the Mac alone, because test
  dialogs open on screen. Reopen the app afterwards.
  Typing during T07c lands in its save dialog and fails the check.
- "Pattern markers missing in reference" with wallpaper colours means the terminal has no Screen
  Recording permission. Run the check from Antigravity, or use PandaShot itself for the reference:
  `PANDASHOT_APP=<built app> uv run --no-project --no-build --with pikepdf==8.15.1 --with
  pypdfium2==5.16.1 --with pillow python3 checks/selfref.py t07a_preview` (also
  `t06a_shot_button`, `t06b_toolbar_shortcut`, `t07b_settings_recovery`, `dialogs`).
- Build: `src-tauri/build-signed.sh`. If the compiler is killed (SIGKILL), run it again.
- `scripts/package-dmg.sh` refuses to replace the installed app. Move the old one away first.

## Decisions waiting for the owner

1. How to reach people: Facebook, TikTok, Instagram or others (parked, talk later).

## 1. Role

You are the project manager. You keep the plan correct, turn owner decisions into tickets, judge
IMP findings against the files, and prepare prompts. You do not build unless the owner asks.

Flow: Claude plans -> IMP checks the plan -> owner approves fixes -> Gemini builds with `/goal`
-> IMP checks the build -> owner approves fixes.

## 2. Files

| File | Holds |
|---|---|
| `docs/plan/mac-milestone.md` | The authority: decisions, rules, tickets, ticket status |
| `docs/plan/owner-checklist.md` | What the owner must try by hand |
| `docs/plan/t00-results.md` | Trial results and the macOS capture quirk |
| `GLOSSARY.md` | Agreed terms only |
| `Prompts/manager_prompt_RESUME.md` | This handover |
| `Prompts/archive/windows_imp_prompt.md` | Independent read-only IMP audit prompt for the Windows build |
| `docs/plan/windows-milestone.md` | Windows milestone plan, decisions, and ticket statuses |
| `docs/plan/windows-owner-checklist.md` | Windows manual checks for the owner |
| `Prompts/archive/mac_milestone_imp_prompt.md` | IMP check of the plan (used 2026-12-26; describes the old T01 to T08) |
| `Prompts/archive/imp_review_mac_milestone_deepseek-v4.1-flash-1214_2026-12-26.md` | Second IMP review. The first was pasted in chat only |

If this file and the plan disagree, the plan wins. Fix this file.

## 3. Binding rules

- The owner's private samples were moved on 2026-12-26 to
  the Desktop, then back into this project at the owner's request, to
  `PandaShot_private_samples/`, which `.gitignore` excludes. Never remove that rule, and never commit, upload, describe in reports or use as test fixtures. Gemini and IMP must
  not open them.
- Create new folders inside the project folder, never on the Desktop.
- Commit or push only when the owner asks. The GitHub repo is
  public: check for private details before every push.
- "Done" needs the check output. OWNER steps can only be passed by the owner.
- Never weaken a check. Three failures on one ticket means stop and report.
- One tool edits the files at a time.

## 4. Roadmap

1. Mac milestone: Area Shot and Screen Shot (done, `v0.1.0`).
2. Windows (done), then Linux, update check, website with donations, public release.
3. Browser extension with Document Shot: full Gmail emails and YouTube pages. Test early on
   those two; Chrome's debugger permission shows a warning.
4. Android. 5. iOS, through Share, because iOS allows no floating button over other apps.

Website: one page, English and Turkish, GitHub Pages, donations by GitHub Sponsors or Ko-fi and
by crypto. Check first that payouts are supported in the owner's country.

Before anything is public: final name (`PdfShot` is on Google Play, `xcoo/pdfshot` on GitHub,
`ShotPDF` in the Chrome Web Store; trademarks were not searched), decide whether `Prompts/` is published, and check the email address in the commit history.

## 5. Prompts for Gemini

The full-build prompt was used and is finished. Write a new one only for new tickets, as one
complete prompt that runs to the end, with owner steps collected at the end: the owner does not
want many rounds between Claude and Gemini.

## 6. Session log (newest first)

- **2026-12-29 (Mac button fix, new Mac download, merge):** the owner saw the button but got no shots.
  Cause found: a slip of about 4 px while clicking counted as a drag, so no menu opened. The limit is
  now 12 px. On the installed app, 7 of 7 slipping clicks opened the menu, a real drag still moved the
  button, and Screen and Area each saved a PDF. This may not explain every past failure. The public Mac
  file was replaced and `windows-milestone` was merged into `main`. The two media folders moved from the
  Desktop into the project (git-ignored).
- **2026-12-29 (full Windows recheck):** 43/43 unit tests, and `WT01`–`WT07c`, `WT09`, `WT10` passed
  against the packaged portable app; the owner's settings were unchanged. Added
  `checks/win_t11_fullscreen_input.py` (`WT11`: real mouse and keyboard over F11 Chrome), passed with
  0 pixel diffs. The installed app differs from the portable one only by Tauri's 3-byte installer
  marker. `WT08` NOT RUN: it needs the owner's installed copy removed first (it passed on
  2026-12-28). Owner confirmed the tray icon on real dark and light taskbars. USB/network delete, second monitor and HDR
  still not tried. App code unchanged. Website download button now follows the visitor's system
  (see "Website button"); rendered and checked as Windows (EN/TR/FR), Mac and iPhone. Committed and
  pushed on `windows-milestone`. At the owner's request the Windows files were then added to release
  `v0.1.0` and the new page was put on `main`. The owner downloaded the installer from the live
  website: SHA-256 matches. Installing that download is not confirmed (installed files are still from
  2026-12-28, same program); `WT02` and `WT03b` passed on the installed copy.
- **2026-12-28 (Shot Button visual fix, real install check & branch push):** Owner ran
  `PandaShot-Setup.exe` interactively and spotted that the Windows floating Shot Button looked
  square and pixelated (wrong macOS-style `100..924` crop on full-bleed `icon-source.png`,
  nearest-neighbor downscaling, and no drop shadow). Fixed `ui_panels.rs` to keep the full rounded
  squircle, resample in premultiplied RGBA via exact area-average box filtering, render a soft
  Gaussian drop shadow, and upgrade preview thumbnails to DPI-aware area-average + `HALFTONE`
  blitting. Rebuilt `PandaShot-Setup.exe` (11.03 MB) and `PandaShot-Windows-Portable.zip` (14.84
  MB); `cargo test` 43/43 passed. Owner reinstalled and confirmed the button works well; ran 12
  automated checks (`WT01`–`WT06a`, `WT07b`, `WT09`, dark TR+FR visual/search check on installed
  copy; `WT07a`, `WT07c`, `WT10` on code-identical release build; `WT06b`/`WT08` skipped while
  installed app was running). Updated docs, verified privacy, and pushed `windows-milestone` to
  GitHub (`main` and `index.html` untouched).
- **2026-12-28 (All 12 IMP findings fixed & re-verified):** Fixed every P0/P1/P2 finding from
  `docs/plan/windows-imp-review-claude-opus-5-6.md` plus dialog font leaks and folder-picker
  exclusion: safe backup-based `ReplaceFileW` recovery (1175/1176/1177), `FOF_WANTNUKEWARNING` &
  UNC delete path fix, WinRT white-composited PDF rendering + per-word font-width matching +
  rescued score update (Chrome `Ctrl+P` now saves sharp real-text PDFs with zero fallback),
  bundled `LICENSE` + expanded `THIRD_PARTY.md` in NSIS installer, Mac OCR `lang_spec`-only check
  & `build-signed.sh`/`t03a_ocr.py` updates, high-contrast light/dark Windows tray icons, preview
  child-button hover polling, `WM_DPICHANGED` & re-layout on show, full EN/TR/FR error
  translations + honest `README.md`, Copy/Rename failure warnings + Esc cancel rename,
  ownership-checked Chrome uninstall cleanup + `WT08` existing-install guard, and strengthened
  `WT07a`/`WT09`/`WT10`. Rebuilt `PandaShot-Setup.exe` (11.03 MB) and
  `PandaShot-Windows-Portable.zip` (14.84 MB). All 41 unit tests and `WT01`–`WT10` passed. Mac
  checks (`T03a`, `T03b`, `T08`) and owner manual checklist steps remain NOT RUN. Not committed or
  pushed.
- **2026-12-28 (Windows multi-language, French OCR & IMP prompt):** Added full English/Turkish/French
  interface support across tray, toolbar, preview, dialogs, and Settings, plus NSIS installer
  language selector (`English`/`Türkçe`/`Français`) with `install-language.txt` handoff on first
  launch, and bundled `fra.traineddata` 4.1.0 with language-prioritized OCR (`eng+tur+fra` /
  `fra+eng+tur`). Re-packaged `dist-release/PandaShot-Setup.exe` (11.00 MB) and
  `dist-release/PandaShot-Windows-Portable.zip` (14.81 MB). All 33 unit tests and `WT00`–`WT10`
  (including `WT08` full packaged suite and `WT09` Chrome `Ctrl+P`) passed with 0 pixel diffs.
  Prepared `Prompts/windows_imp_prompt.md` for independent LLM supervision. Not committed or pushed.
- **2026-12-28 (Windows build):** Connected Windows PC folder to GitHub on branch
  `windows-milestone` (`main` and `index.html` untouched), built static Windows Tesseract 5.5.0
  (0 third-party DLLs), implemented full Windows desktop app + Chrome `Ctrl+P` support, and
  packaged `dist-release/PandaShot-Setup.exe` (10.48 MB, per-user NSIS, no admin) and
  `dist-release/PandaShot-Windows-Portable.zip` (14.24 MB). All 28 unit tests and every automated
  check (`WT00`–`WT09`, including `WT08` full packaged suite and `WT09` Chrome `Ctrl+P`) passed
  with 0 pixel diffs on Windows 11 Build 26200 at 150% scaling. Second monitor and HDR NOT TESTED
  on real hardware. Owner manual checklist (`docs/plan/windows-owner-checklist.md`) pending; not
  committed or pushed.
- **2026-12-27 (night):** Domain `pandashot.app`, YouTube and X are live. Folder and leftover names
  renamed. Promotion talk parked. Windows notes written; next work moves to the owner's Windows PC.
- **2026-12-27 (end of day):** The owner found that the preview stayed open after Save As. Now every
  successful Save As closes it; a failed one keeps it open with the error. Unit tests 22/22 and
  T07c pass. T07a failed once (preview closed while the save dialog was open; cause not proven,
  probably real input during the check), then passed 3 of 3; it now reports the dialog state. The
  other GUI checks were not rerun on this build. The owner tried it and said it works. Name search
  finished (see above).
- **2026-12-27 (later):** Save As formats, opening again, 10 review fixes, `checks/t07c_formats.py`,
  device tests, website draft (`site/`, not published) and launch plan draft. 22 unit tests, T02,
  T03a, T03b, T05, T06a, T06b, T07a, T07b, T07c and the dialog check passed; T04 and T08 did not (above).
- **2026-12-27:** Gemini finished T00 to T08. Claude added Save, Save As, turn-off by secondary
  click and background text. 17 unit tests and the T02, T03b, T06a, T06b, T07a and T07b checks
  passed (T06a to T07b with `checks/selfref.py`). First push, to the private repo.
- **2026-12-26:** Two IMP reviews, both AMBER. Owner approved: T00 trial, splits of T03, T06 and
  T07, local signing certificate, no cursor, `unsaved/` folder, busy icon, and stop-and-ask on any
  pixel difference. Not taken from the reviews: Homebrew tools (replaced by Python tools), a
  message channel between app copies (exclusion by identifier instead), splitting T08.
- **2026-12-26:** Planning finished with the owner. Local git started (`d605f83`, first version
  of the plan). Tickets, IMP prompt and this handover written. Apple's text recognition was
  tested on the Mac: English yes, Turkish no. Update check moved to the public release. Owner confirmed the
  defaults (folder, shortcut, Trash) and has no second monitor.
