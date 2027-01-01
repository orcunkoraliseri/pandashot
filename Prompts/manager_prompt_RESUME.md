# PandaShot Manager Prompt - session handover

**Last updated:** 2027-01-01. Edit in place; never fork copies. Keep it short: details belong in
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
> It has the fix for clicks on the Shot Button that slipped a few pixels and did nothing,
> and the PDF highlight fix.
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
> 1 (done) Mac download; 2 (done) YouTube channel with one wide video and Shorts 1 to 4, 7 and 8, and X
> (https://x.com/pandashotapp) with the same Shorts; Facebook is on hold, see "How to reach people";
> 3 (done) Windows version; 4 (done) the website offers both Mac and Windows; 5 the open
> items in "Left to do" and in the Windows "Next steps".
>
> **Now (2027-01-01, on the Mac; branch `android-milestone` pushed, not merged to `main`).** In this order:
> 1. (done) **Windows update:** public since 2026-12-29, see the Windows section. Only hand checks are left there.
> 2. **Instagram: done 2026-12-30** (https://www.instagram.com/pandashotapp/): picture, bio and Shorts 1 to 4, 7 and 8.
>    Short 4 is now the corrected copy ("For Mac and Windows") on all four platforms: YouTube
>    (`https://youtube.com/shorts/x-Ra-DRTm5s`, old `MoAHxFicHRg` deleted), X (old Dec 27 post deleted),
>    Instagram and TikTok. X's bio is now updated to "For Mac and Windows." (matching Instagram).
>    **TikTok: done 2026-12-30** (https://www.tiktok.com/@pandashotapp): profile picture, display name (`PandaShot`),
>    bio (`Screenshots you can search 🐼 Free, open source. Mac & Windows. pandashot.app`), and Shorts 1 to 4, 7 and 8
>    all with "AI-generated content" and "Your brand" turned on. Short 4 is the corrected copy ("For Mac and Windows").
>    All 6 Shorts show "Everyone" in TikTok Studio (Short 8 cleared review).
> 3. **Chrome Web Store: SUBMITTED 2026-12-30, status "Pending review"** (version 0.1.1, store ID
>    `ielfefcfefnjceipiopmmdcjhgajocmp`). Wait for Google's email; the review may be slow because of the access to all
>    sites. Dashboard: https://chrome.google.com/webstore/devconsole. Two publishers there are both named PandaShot:
>    the right one has the item in "Items" and an ID starting with `835d49ce`; `bb8ebd67` is empty, never use it.
>    Not confirmed: whether the final test instructions include the Mac steps (a Windows-only text was saved first).
>    Once the add-on is public, save one page with it on the Mac and one on Windows: this was never tried.
> 4. **Shorts 5 and 6:** finished with captions, not posted. Post them on YouTube, X and Instagram once the Chrome add-on is
>    public. They are in `PandaShot Short 5 - whole page` and `PandaShot Short 6 - only the email` on the Mac Desktop,
>    with their texts in `post.md`. Shorts 7 and 8 were posted on both on 2026-12-29. On the Mac, the local skill
>    `post-short` (in `.claude/skills/`, not on GitHub) adds captions and posts through the owner's signed-in Chrome.
> 5. **Free marketing — 15 live screen demos (EN/FR/TR, 2026-12-30):** 15 real screen recordings of PandaShot
>    (5 everyday topics × English, French, Turkish; folders `9-live-receipt-demo` through `23-live-tr-study` in
>    `PandaShot archive/PandaShot video vertical/`) are recorded, visually verified, and paired with localized `post.md`
>    captions. Scheduled every Monday at 12:00 PM London time from 2027-01-04 to 2027-04-12:
>    - **X (`@pandashotapp`):** all 15 Mondays scheduled and verified on `x.com/compose/post/unsent/scheduled`.
>    - **YouTube Shorts:** all 15 Mondays (Jan 4 – Apr 12, 2027) scheduled and verified in YouTube Studio (Weeks 10–15
>      completed 2027-01-01: `_Fi4Sorb2OY`, `hk1JjA2wy-Q`, `X0r8UaZCH8o`, `PYyiOBCQcO0`, `yi20mozByUc`, `__xBDmUorn0`).
>    - **Google Calendar (owner's personal calendar):** all 15 Monday-noon London reminders updated to `Instagram & TikTok`
>      with exact file paths, copy-paste captions, and scheduled YouTube links. Real screen recordings — do NOT
>      enable "AI-generated content" on TikTok.
>    - **Updated Marketing & Search Implementation Plan (`docs/plan/launch-plan.md`, 2027-01-01):** full record of what
>      is done so far plus the next 4 phases: Phase 0 finish Weeks 10–15 YouTube Shorts today and post Monday demos;
>      Phase 1 Google SEO + AI search optimization (Gemini, Claude, ChatGPT) on `pandashot.app` (`robots.txt`,
>      `sitemap.xml`, `llms.txt`, JSON-LD, `/faq.html`, `/compare.html`, `/tr/`, `/fr/`, Search Console & Bing);
>      Phase 2 GitHub repo metadata/README/Discussions + directories; Phase 3 Reddit posts & helpful comments; Phase 4
>      monthly privacy-free AI visibility check. Phase 1 (`pandashot.app` SEO/AI search pages, Google Search Console
>      DNS verification + sitemap + 5/5 indexing requests, Bing Webmaster Tools import + sitemap) and Phase 2 (README
>      showcase, issue templates, live GitHub About description, homepage `https://pandashot.app`, 14 topics, and
>      Discussions with 3 starter threads, #1 pinned) are all completed and verified on 2027-01-01. **LibHunt** is live
>      (`https://www.libhunt.com/r/pandashot`, auto-approved; 12 extra topics pending review), **AlternativeTo** was
>      submitted (free normal queue, zero missing items, 6 alternatives linked), **SaaSHub** was submitted free
>      (`https://www.saashub.com/pandashot`, pending approval; 6 competitors + 8 categories), and **OpenAlternative**
>      is deferred until 50+ stars (250+ if < 6 months old; currently 0 stars). Mac & Windows only; Android real-phone
>      tests later. Next: Wave-1 Reddit posts (`r/opensource`, `r/macapps`, `r/windowsapps`) & Awesome-list PRs.
> 6. **Android app (built & emulator-verified across Android 10/11/15 on branch `android-milestone`, not merged to `main`):**
>    all automated checks (`AT01`–`AT08`, 27/27 runs) and unit tests passed on exact final code after two Claude IMP
>    review/fix cycles + 2 multi-API bug fixes; signed `dist-release/PandaShot-Android.apk` (55 MiB) and
>    `dist-release/PandaShot-Android.aab` (20 MiB) are ready; `index.html` is untouched; see **"Android version"**
>    below. Remaining: optional final IMP review, owner real-phone checklist (`docs/plan/android-owner-checklist.md`)
>    on the spare Android phone, then merge/release/website update once approved. Then **Step 11: More
>    languages (Spanish, Hindi & Chinese)** across Mac/Windows/Android + website + localized demos, then **Step 12:
>    AI summary** (`docs/plan/timeline.html` updated). The iPad app and yearly Apple fee still wait.
>
> Website French note (done): `index.html` was pushed to `main` (`32a0088`) and verified live on `https://pandashot.app`
> (Mac now lists English, Turkish and French in EN, TR and FR, matching the bundled `fra.traineddata` and Windows).
>
> **How to reach people:** Instagram and TikTok are decided (2026-12-29), see "Now" item 2. Facebook is still
> undecided: do not create an account or post there until the owner decides. Shorts 1 to 4, 7 and 8 are in
> `~/Desktop/PandaShot/PandaShot archive/PandaShot video vertical/` (Mac only, not on GitHub), with captions, titles and links. Full marketing & search plan (done so far + AI search, Google SEO, GitHub, Reddit): `docs/plan/launch-plan.md`.
> Owner's rule: promotion texts never say Mac-only; Windows and Linux are "planned".
> Use the project's help Gmail for new accounts; the owner has it.
>
> **Folder rename: done 2026-12-27.** The Mac project folder is `~/Desktop/PandaShot` and the
> private samples folder inside it is `PandaShot_private_samples/`. "pdfShot" stays only where it is
> needed: the signing certificate `pdfShot Local Dev` (a new name would reset the Mac permissions),
> the code that copies settings from the old app, the two ignore rules, and history notes.
>
> **Mac download: live since 2026-12-27, replaced 2026-12-29.** Release `v0.1.0` holds `PandaShot.dmg`
> (code of `92ff184`, SHA-256 `431992efc3796263ee38f9706b11b559862e9f2fe70511f77d5e06631e3d754d`); the
> live button points to the latest release. Older files are kept in
> `dist-release/` (`PandaShot-v0.1.0-29dec-menu.dmg`, `PandaShot-v0.1.0-29dec-highlight.dmg`, `PandaShot-v0.1.0-29dec-button.dmg` and `PandaShot-v0.1.0-27dec.dmg`). The full T08 passed on this version on 2026-12-29. Not tried: a first install on another Mac with Apple's warning.
> For a new release, keep the file name `PandaShot.dmg`, or the website button breaks.
>
> **Website:** on the website, always write the owner's name as "Orcun Koral Iseri" (plain letters, all languages).
> https://pandashot.app (one screen, EN/TR/FR, owner approved). `FILES` in the page says which downloads are live.
> The domain is bought (Porkbun); keep the `CNAME` file in the repository root. Still to check: trademark registers and the App Store.
> Then the owner tests below and the marketing/search rollout in `docs/plan/launch-plan.md`.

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
- **Public Windows files replaced (2026-12-29, code of `8e3f4a7`):** release `v0.1.0` now holds
  `PandaShot-Setup.exe` SHA-256 `ef810ab39ea24ff4368abab653e271c0127205baa38cb10b9fc7a9975b52583d` and
  `PandaShot-Windows-Portable.zip` SHA-256 `44fd7792f72e4620434f97d58c9907403eda9278e4982908d3c98a08b8f713cb`;
  both public downloads were checked. They accept the store add-on and have the 12 px button limit. The files
  listed under "Built release artifacts" above are the older ones, kept in `dist-release/windows-28dec-backup/`.
- **Next steps:**
  0. (done) New Windows build for the Chrome Web Store add-on: built, tested, installed and public. Not tried:
     saving a page with the store add-on itself, because it is not public yet.
  1. Next time the owner is at the Windows PC: remaining manual checks in `docs/plan/windows-owner-checklist.md` (busy
     tray icon, USB/network permanent-delete warning; F11 typing now also passes in `WT11`).
     (done) The full `WT08`, with install and uninstall, passed on this build on 2026-12-29.
  2. (done) The 12 px Shot Button limit is in the public Windows files and passed `WT12`.
  - Note: Unsigned Windows installer triggers Windows SmartScreen (**More info → Run anyway**).

## Android version (Share Shot + Home-Screen Widget + IMP fixes on `android-milestone`, 2027-01-01 — paused before API 30 finish & API 29 sweep)

- **Branch & working tree:** `android-milestone` (committed & pushed on top of `1088d09`; `index.html` untouched; not merged to `main`). Full plan and verification log: `docs/plan/android-milestone.md`. Full Claude IMP audit: `docs/plan/android-imp-full-result.md` (verdict: **AMBER**).
- **Scope & design:** Android 10+ (`minSdk 29`, `targetSdk 35`, `arm64-v8a` + `armeabi-v7a`, 16 KB ELF aligned). Integrates with Android's native screenshot flow (**Share → PandaShot**, in-app Photo Picker, Quick Settings tile, **Share Shot menu** with PDF/PNG/JPEG selector, Gmail/Email with prefilled subject & clean `FileProvider` filenames, Google Drive, More apps, and Copy recognized text, plus **Home-Screen Widget** `PandaShot Quick Actions` with responsive compact/medium/full layouts, 1-tap Convert Latest with dedup, Pick Shot, Latest saved open/share, and Settings widget controls). Zero runtime permissions, zero `INTERNET` permission, zero Google Play Services. Shared Rust PDF core (`crates/pandashot-core`) + pinned Tesseract 5.5.0 JNI (EN/TR/FR). Saves to `Documents/PandaShot` on Android 11+ and `Download/PandaShot` on Android 10 (API 30+ also lists prior Android 10 `Download/PandaShot` PDFs).
- **Full IMP fixes implemented (2027-01-01, 14/15 findings addressed; Finding #14 demo videos deferred by owner):**
  - **P1 #1 (widget sizing):** Added `widget_pandashot_medium.xml`, tightened `compact`/`medium`/`full` layouts (0 ellipsizing at `250×150 dp` 4×2 across EN/TR/FR), switched `PandaShotWidgetProvider` to `SizeF` map on API 31+ and dual landscape/portrait `RemoteViews` on API 29–30 (`< 125 dp` compact, `125–214 dp` medium with Latest saved + Share, `>= 215 dp` full).
  - **P1 #2 (OEM Screenshots folder link):** Defaults picker to `DCIM/Screenshots` on Samsung/Xiaomi/Redmi/POCO (`Pictures/Screenshots` elsewhere), names both in EN/TR/FR dialogs, and warns when a linked folder has no images yet.
  - **P1 #3 (permanent checks + mutation proofs):** Added `checks/android_t09_share_sheet.py` (`AT09`) and `checks/android_t10_widget.py` (`AT10`) wired into `checks/run-android.sh`, plus debug-only test modes (`read_clipboard`, `share_sheet_probe`, `inspect_exports`, `widget_probe`, `screenshots_probe`). Proved both catch real mutations on API 35 (`AT09` raw `ACTION_SEND` subject; `AT10` compact layout for medium portrait) and restored cleanly.
  - **P2 #4–#13:** Slow-OCR wait on `AppRuntime.shareExecutor` with `ActiveShotRegistry.awaitOcrFinished` and UI waiting notice; locked atomic `AppSettings.update`; `releasePersistableUriPermission` on Unlink/Change/Reset (respecting shared save folder) and `TransientError` vs `PermissionLost` split; EN/TR/FR + `ACTION_SEND` title cleanup; `"No text found"` for 0-word PDFs before/after reopen; `ShareShotSheet` `verticalScroll` + `FlowRow`; saved `pendingConvertAfterFolderLink`, Convert Latest busy guard + dedup + `cancelCrop` cleanup; `CropMath.computeEdgeExclusionBands` protecting all 4 corners on tall selections (`<= 192 dp`/edge); `PdfTextExtractor` `FileChannel` streaming + 4 MB/8 MB/24 MB bounds + zlib-bomb cap + dedicated `AppRuntime.widgetExecutor`; 24-hour startup `exports/` retention.
  - **P2 #15 (docs):** Updated `docs/plan/android-owner-checklist.md`, `docs/plan/android-milestone.md`, and this file.
- **Latest signed release artifacts (from API 35 `AT08`, gitignored in `dist-release/`):**
  - `dist-release/PandaShot-Android.apk`: `57,507,533` bytes, SHA-256 `fe06bf1ee3b633d147a74c169d91ca097ceba4c337f482c9edbe164a7d2b7dbd`
  - `dist-release/PandaShot-Android.aab`: `20,970,221` bytes, SHA-256 `0bb6985007200f27b872c72816ccd85d1108e69a6e8690315f39b39182c8c0e4`
  - Audits PASS: `apksigner` valid; manifest ONLY `DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` (debug components absent); 2 DEX files zero-network/zero-Play-Services; 6 native libs 16 KB ELF aligned; `LICENSE` & `THIRD_PARTY.md` match; cleanliness & negative PDF self-test PASS; `src-tauri` `36/36` PASS; `index.html` untouched.
  - Local release signing keystore is stored outside git; back it up offline before public release.
- **Verification status (exact final code, 2027-01-01; all emulators shut down cleanly):**
  - Unit tests: `crates/pandashot-core` `5/5 PASS`, `src-tauri` `36/36 PASS`, Android `testDebugUnitTest` + `testReleaseUnitTest` + `assembleDebug` `BUILD SUCCESSFUL` (includes 110 MB sparse PDF extraction, 12 MB zlib bomb rejection, 24h retention, widget tiering, 0-word preview status, OEM defaults, permission flags, 4-corner exclusion math).
  - Mutation proofs on API 35: `AT09` (`ACTION_SEND` raw subject) caught & restored; `AT10` (compact for medium portrait) caught & restored.
  - **Android 15 (`pandashot_api35`, API 35): 11/11 PASS** (`AT01`–`AT10` incl. 4-corner tall gesture-nav check in `AT05`, widget open/share & exact URI Unlink in `AT10`, plus `AT08`).
  - **Android 11 (`pandashot_api30`, API 30): 9/11 PASS** (`AT01`–`AT07` + `AT09` PASS; `AT10` passed widget/settings/permission/OEM probes and only failed in `grant_folder_via_documents_ui` — tapping `Documents` left `DocumentsUI` at root `visible=[..., ('Documents', ''), ...]`, likely needing click on the row container or checking `bounds`; `AT10` re-run & `AT08` paused for next session).
  - **Android 10 (`pandashot_api29`, API 29): NOT YET RUN** on today's code.
- **NOT TESTED:** Android 11 `AT10` (re-run after helper fix) & `AT08`, full Android 10 `AT01`–`AT10` + `AT08`, real physical Android phone (pending `docs/plan/android-owner-checklist.md`), Gmail & Google Drive apps live on a real phone, `armeabi-v7a` 32-bit device runtime (compiled + 16 KB ELF audited only), Android tablets, Huawei tablets (HarmonyOS / EMUI), HEIC photos on a real phone, Windows compilation of `src-tauri/`, and re-recording demo videos (Finding #14 deferred; existing 10 videos in `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/`).
- **Resume here (next session):**
  1. Run `AT10` + `AT08` on `pandashot_api30` (Android 11), and full `AT01`–`AT10` + `AT08` on `pandashot_api29` (Android 10); verify final APK/AAB SHA-256 values match.
  2. Only with owner approval: update private Google Drive folder `PandaShot Android Test` (`1fkvf8eypcX-RgvxMFnykqfk7hcOO9PIC`, replacing file `1pc0NmHkFbf433k9EJAr78ohAa51QQbGZ`) with latest `dist-release/PandaShot-Android.apk` (`fe06bf1e...`) and test on a real Android phone using `docs/plan/android-owner-checklist.md`.
  3. Decide on Finding #14 demo video re-recording, optional quick IMP re-check, and backing up the signing keystore offline. Do NOT touch `index.html` or merge to `main` before real-phone approval.

## Left to do on the Mac milestone

**Resume here (owner stopped on 2026-12-29, will continue the next day):**

1. (done) The notes in `docs/plan/` are updated. The owner confirmed only that the button stays in the same
   place after reopening; the other hand checks were done by Claude.
2. (done) Notes committed and pushed at the owner's request. `.idea/` is not ours; leave it out.
3. (done) Unmodified `T04` and the full `T08`, including its offline capture, passed on the installed app on
   2026-12-29. PyCharm (which runs Claude) now has Screen Recording permission. Before `T08`, quit the owner's own
   PandaShot: its Shot Button shows in the reference photo and fails `T06a`. Nobody may touch the computer
   during the run: a second run failed on a focus change to PyCharm, probably the owner typing (not proven).
4. Not testable here: a second monitor, a real Intel Mac, a real USB stick, macOS versions other than 13.5.2.
5. Apple fee: the owner decided on 2026-12-29 to wait until the iPad app starts. Do not ask again before then.
   Next: Windows build and test (see the Windows section), then Android, iPadOS and
   marketing (Instagram, TikTok). Simple plan: `docs/plan/timeline.html`. Optional: IMP code review.
6. Later idea (owner, 2026-12-29), not before Windows is finished: **AI summary of a PDF**. Proposed shape, not
   final: an optional "Summarize" button after a Shot, mainly for long Chrome pages; a small language model on the
   user's own computer, nothing sent online; the model is a separate optional download (often 1 GB or more); the
   result is a second PDF marked "AI summary" and the original PDF never changes. First step is only a trial: 10
   long pages in English, Turkish and French, checked for mistakes and invented facts. Build only if it is good enough.

**Test results, 2026-12-29, build of `9769f12`:**

- On the installed app: 36 unit tests, `T02`, `T03a`, `T03b`, `T05`, `T06a`, `T06b`, `T07a`, `T07b`, `T07c` and the
  `T08` parts for bundle, cleanliness, no network code and Rosetta passed. Screen-reading tests used
  `checks/selfref.py`. No connections were seen during one Screen and one Area Shot.
- `T04` with `selfref.py` (magenta window confirmed by the window list, not a photo) failed once in the
  unwritable-folder step (no `st3.json`), then passed 3 of 3. That step alone passed 31 of 31. Cause unknown.
- `T03a` uses random pages and is sometimes below its limit: 3 of 9 earlier runs failed on `fr_dark` at 94.6%
  (limit 95%). The old app passed 5 of 5; both apps read one same image identically.
- Real mouse, same source before final packaging: button drag and position after reopening, toolbar, Esc, both
  Shots, Save, Save As PNG/JPEG/TIFF, button at the screen top, Turn Off and back, full-screen Chrome, a FAT disk
  image in place of a USB stick, and the no-permission message all worked.
- PDF highlight: invisible letters now have a full-size, zero-area outline (`ttf_glyphless.rs`); `T03b` checks it.
  Real Chrome already drew the old highlight correctly.

The full-build prompt was used and is finished. Write a new one only for new tickets, as one
complete prompt that runs to the end, with owner steps collected at the end: the owner does not
want many rounds between Claude and Gemini.

## 6. Session log (newest first)

- **2027-01-01 (Mac, Android Share Shot + Home-Screen Widget + full IMP audit fixes paused before API 30 finish & API 29 sweep):**
  Implemented all 14 owner-approved findings (`#1`–`#13` code/tests + `#15` docs; `#14` video re-recording deferred) from
  `docs/plan/android-imp-full-result.md` (committed & pushed on `android-milestone`, `index.html` untouched). Unit tests PASS
  (`pandashot-core` `5/5`, `src-tauri` `36/36`, Android debug + release unit tests), mutation proofs for `AT09` and `AT10`
  PASS & restored, **API 35 `11/11` PASS** (`AT01`–`AT10` + `AT08`; APK `57,507,533 B`, SHA-256 `fe06bf1e...`; AAB
  `20,970,221 B`, SHA-256 `0bb69850...`), **API 30 `9/11` PASS** (`AT01`–`AT07` + `AT09`; `AT10` helper hardened and
  paused before re-run/`AT08`), **API 29 pending**. Emulators shut down cleanly for session close; committed & pushed to `android-milestone`.

- **2027-01-01 (Mac, two GitHub Awesome-list PRs opened & verified):** forked & opened
  `https://github.com/jaywcjlove/awesome-mac/pull/7232` (122K stars; `README.md`, `README-zh.md`, `README-ja.md`,
  `README-ko.md`, `README-pt.md` under Screenshot Tools) and
  `https://github.com/serhii-londar/open-source-mac-os-apps/pull/3456` (52.7K stars; valid JSON entry in
  `applications.json` between `Pake` and `PaperPull`, all URLs HTTP 200). Skipped `0PandaDEV/awesome-windows` (50+
  star minimum) and `tauri-apps/awesome-tauri` (no Apps section).

- **2027-01-01 (Mac, `r/coolgithubprojects` attempt — Reddit site-wide filter):** checked `r/coolgithubprojects`
  (no age/karma rule; requires GitHub link + AI disclosure) and `r/DigitalEscapeTools` (requires flair; `Stop AI` app).
  User posted shortened draft `https://www.reddit.com/r/coolgithubprojects/comments/1yyz2ui/pandashot_free_gpl30_offline_screenshot_tool_for/`,
  which was caught by **Reddit's site-wide automated filters** (no mod comment; likely 1 karma + 2 link posts 12 min apart).
  Decision/note: pause new Reddit submissions on `u/No_Friend8992`, optionally send one polite modmail to
  `r/coolgithubprojects` to release it, and warm up the account with helpful non-promo comments first. Next best channel
  with no karma barrier: GitHub Awesome-list PRs (`awesome-mac`, `awesome-windows`, `awesome-pdf`, etc.).

- **2027-01-01 (Mac, `r/opensource` attempt — account-age rule discovered):** posted `https://www.reddit.com/r/opensource/comments/1yyyrwl/i_built_pandashot_a_free_gpl30_offline_screenshot/`
  with `Promotional` flair; `u/AutoModerator` auto-removed it immediately because `r/opensource` requires accounts to be
  at least 1 year old (no exceptions), and `u/No_Friend8992` is 3 months old with 1 karma. Note: do not repost on
  `r/opensource` until account turns 1 year old (~late 2027); check `r/coolgithubprojects` rules first or grow karma
  with helpful comments and pursue GitHub Awesome-list PRs / Show HN.

- **2027-01-01 (Mac, SaaSHub submitted & verified):** owner submitted the free **SaaSHub** product form directly;
  selected 6 screenshot/OCR competitors (`Greenshot`, `LightShot`, `Snipping Tool`, `PicPick`, `FastStone Capture`,
  `Screenshot Text`) and 5 extra categories (`Screenshot Annotation`, `PDF Tools`, `Image Recognition`,
  `Office & Productivity`, `Tool`). Confirmed `https://www.saashub.com/pandashot` loads HTTP 200 (`Pending approval...`,
  8 categories listed).

- **2027-01-01 (Mac, LibHunt live + OpenAlternative deferred + SaaSHub ready for owner):** **LibHunt** submitted &
  auto-approved live at `https://www.libhunt.com/r/pandashot` (Rust, GPL-3.0, `pandashot.app`, `faq.html`; `ScreenShot`
  topic live, 12 extra topics submitted for review). **OpenAlternative** skipped for now (requires 250+ GitHub stars
  under 6 months old / 50+ after; repo currently has 0 stars, created 2026-12-27). **SaaSHub** checked (not listed;
  free option open at `https://www.saashub.com/services/new?url=https%3A%2F%2Fpandashot.app&commit=Continue`, requires
  contact email and asks humans — not AI — to submit).

- **2027-01-01 (Mac, AlternativeTo submitted & verified):** submitted `PandaShot` to AlternativeTo (`https://alternativeto.net/software/pandashot/`,
  Mac & Windows only, GPL-3.0, EN/TR/FR, icon + `og-image.png`, 4 socials, short + full description, 6 alternatives:
  Snagit, CleanShot X, ShareX, Lightshot, Snipping Tool, Preview). Verified zero warnings (`Nothing required is missing`)
  in the free normal queue (long review queue; optional $25/$35 paid skip untouched).

- **2027-01-01 (Mac, Google Search Console & Bing Webmaster Tools completed & verified):** added Porkbun `TXT`
  verification record (`google-site-verification=drVZMQCZE-rDby5hQnPIN_J7FaC8Gt2htLDbBJq3t38`, verified live via `dig`,
  existing ALIAS/CNAME untouched; `/` and `/sitemap.xml` HTTP 200), verified `pandashot.app` in Google Search Console,
  submitted `https://pandashot.app/sitemap.xml` (`Success`, 7 pages discovered), and requested indexing on `/`,
  `/faq.html`, `/compare.html`, `/tr/`, and `/fr/` (5/5 queued). Imported `https://pandashot.app/` into Bing Webmaster
  Tools and submitted `https://pandashot.app/sitemap.xml` (`Processing`, 0 errors/warnings). Also confirmed all 15 X
  posts match the 15 scheduled YouTube Shorts, and checked `v0.1.0` GitHub Releases counts (`2` each for
  `PandaShot.dmg`, `PandaShot-Setup.exe`, `PandaShot-Windows-Portable.zip`).

- **2027-01-01 (Mac, YouTube Shorts weeks 10–15 scheduled & calendar updated):** ran `yt_schedule_batch.py 10`
  in a new Chrome tab (music tab untouched), scheduling Mar 8 – Apr 12 (`_Fi4Sorb2OY`, `hk1JjA2wy-Q`, `X0r8UaZCH8o`,
  `PYyiOBCQcO0`, `yi20mozByUc`, `__xBDmUorn0`). Verified all 15 Mondays (`Jan 4`–`Apr 12`) as `Scheduled` in YouTube
  Studio and updated Weeks 10–15 Google Calendar reminders to drop `& YouTube` and include each YouTube Short URL.

- **2027-01-01 (Mac, live GitHub repository setup completed & verified):** updated `orcunkoraliseri/pandashot`
  About description, homepage (`https://pandashot.app`), and all 14 topics, enabled **Discussions**, and posted 3
  starter threads (`#1` Announcements welcome, pinned; `#2` Show and tell; `#3` Q&A Gatekeeper/SmartScreen). Verified
  live via GitHub API (`description`, `homepage`, 14 `topics`, `has_discussions: true`) and HTTP 200 on `/discussions/1`–`3`.

- **2027-01-01 (Mac, marketing & AI/Google search plan updated + Phase 1 & 2 published live on `main`):** audited live discovery gaps (`pandashot.app` missing
  `robots.txt`/`sitemap.xml`/`llms.txt`/structured data/crawlable TR & FR pages; GitHub repo description still says
  `"PandaShot website"` with empty homepage, empty topics, and Discussions disabled). Replaced the Dec 27 draft in
  `docs/plan/launch-plan.md` with the full marketing & search implementation plan (done so far + Phases 0–4), updated
  `docs/plan/timeline.html` (Step 10) and `Prompts/manager_prompt_RESUME.md`, and published all Phase 1 & 2 files
  cleanly onto `main` (`robots.txt`, `sitemap.xml`, `llms.txt`, `og-image.png`, updated `index.html`/`privacy.html`/`README.md`,
  `faq.html`, `compare.html`, `tr/index.html`, `fr/index.html`, `.github/ISSUE_TEMPLATE/*`, plus local gitignored
  `PandaShot archive/marketing-drafts.md`), verified live on `pandashot.app`, and saved/synced `android-milestone` notes
  with `main` while keeping Android code separate until real-phone testing.

- **2026-12-31 (Mac, Android milestone built, two IMP fix rounds & multi-API verified):** built the Android 10+ app on
  branch `android-milestone` (pushed, not merged to `main`; `index.html` untouched) with shared Rust PDF core (`crates/pandashot-core`),
  pinned Tesseract 5.5.0 JNI (EN/TR/FR), zero permissions/internet/Play Services, and signed
  `dist-release/PandaShot-Android.apk` (`57,331,452` B, SHA-256 `198601f2...19d33b3`) + `PandaShot-Android.aab`
  (`20,897,513` B, SHA-256 `dc3740a3...24a59`). Fixed all 12 findings from Claude's first IMP review
  (`docs/plan/android-imp-result-claude.md`), all 10 findings (3 P1, 7 P2) from Claude's IMP re-check
  (`docs/plan/android-imp-recheck-result-claude.md`), and 2 bonus multi-API bugs caught on Android 10/11 (API 30
  mid-drag crop gesture cancellation; API 29 Scoped Storage unowned-file collision retry), plus proved all 4 negative
  test-mutation checks. On exact final code: `pandashot-core` 5/5, `src-tauri` 36/36, Android unit tests green, and
  full `AT01`–`AT08` passed across Android 10 (API 29), Android 11 (API 30), and Android 15 (API 35) emulators
  (27/27 runs, including Airplane Mode release APK). NOT TESTED: real Android phone, `armeabi-v7a` runtime,
  Android/Huawei tablets, real-phone HEIC, Windows Rust compile. Next: owner spare-phone check
  (`docs/plan/android-owner-checklist.md`) and optional final IMP check before any commit, merge, or website update.

- **2026-12-30 (Mac, 15 live screen demos + Monday-noon schedule + timeline update):** updated `docs/plan/timeline.html`
  (added Step 11 More languages: Spanish, Hindi & Chinese after Android; moved AI summary to Step 12; refreshed Step 10).
  Recorded and visually verified 11 new localized live screen demos (full EN/FR/TR headings, bottom pills, Find bars, and
  `post.md` captions) alongside the 4 finished EN demos = 15 videos total (`9`–`23`, 5 topics × 3 languages). Scheduled
  interleaved Mondays at 12:00 PM London time (2027-01-04 to 2027-04-12): all 15 verified in X's scheduled queue; Weeks
  1–9 verified scheduled on YouTube (`_r2IrG8I1I0`, `hOglKuxWJAw`, `WADa-Jz0dLI`, `yEkadDgk4kA`, `ZOKaEpx-3GY`,
  `gEs8MoYqMMw`, `A9qfVPF3c18`, `7JsNEczKmSM`, `s-dkayk0LNE`) before hitting YouTube's 24h daily upload cap on Week 10
  (6 remaining for tomorrow); created and verified all 15 Monday-noon Google Calendar reminders with video paths and
  ready-to-paste captions for Instagram & TikTok (plus YouTube on Weeks 10–15). Next: on **2027-01-01** (two days
  later), schedule the remaining 6 YouTube Shorts (Weeks 10–15: Mar 8 – Apr 12) via `yt_schedule_batch.py 10` and
  update those 6 Google Calendar reminders to drop `& YouTube`.

- **2026-12-30 (Mac, website & social cleanups):** replaced the older "coming soon" Short 4 on YouTube
  (`https://youtube.com/shorts/x-Ra-DRTm5s`, old `MoAHxFicHRg` deleted) and X (old Dec 27 post deleted), pushed the
  `index.html` Mac French OCR update to `main` (`32a0088`) and verified all three languages live on
  `https://pandashot.app`, and updated the X bio on `@pandashotapp` to `"For Mac and Windows."` (verified live after
  reload). Next: free marketing across the four social accounts, then Android (and Shorts 5 and 6 once Chrome review
  finishes).

- **2026-12-30 (Mac, TikTok finished):** checked Short 2 (now public), uploaded Shorts 3, 4 (Mac and Windows copy),
  7 and 8 with the AI-generated and "Your brand" labels verified on each draft, and later set the profile picture,
  display name (`PandaShot`) and 77-character bio (`Screenshots you can search 🐼 Free, open source. Mac & Windows.
  pandashot.app`). Confirmed in TikTok Studio that all 6 Shorts (including Short 8) are "Everyone", and verified the
  reloaded profile. Next: marketing and costs, then Android (and Shorts 5 and 6 once the Chrome add-on is public).

- **2026-12-30 (Mac, TikTok):** the owner opened the account; Shorts 1 and 2 posted with the AI and "Your brand" labels,
  then the owner had to leave. Also checked: the public Mac download is the same file as the final build, and no app
  code changed since. Next: the four other Shorts and the profile, then marketing and its costs, then Android.

- **2026-12-30 (Mac, Chrome store):** pulled `main`. The owner submitted the add-on; the dashboard shows "Pending
  review". Instagram opened and six
  Shorts posted there. Next: TikTok, then a talk on marketing and its costs, then Android.

- **2026-12-29 (full Windows install check):** with the owner's OK, the installed copy was removed silently while
  running (program, shortcuts and Chrome link gone; settings kept), the full `WT08` passed, and the same public
  installer put the app back. Program and settings are identical to before. This replaces "NOT RUN" in the entry below.

- **2026-12-29 (Windows build for the store add-on):** built from `main`. 44/44 unit tests; `WT01`-`WT07c` and
  `WT09`-`WT12` passed on the portable copy. New `WT12`: the app answers `hello` for both add-on IDs, a normal start
  writes both in the Chrome file, slips up to 16 px at 150% open the menu and longer moves drag. `WT08`: only its
  licence, cleanliness and no-network parts ran and passed; its install and uninstall parts were NOT RUN, because the
  owner's copy is installed. `WT09` failed to save `long.html` once while other checks ran on a fully loaded PC (the
  page had not scrolled, so the key probably came too early; not proven), then saved both pages in 6 of 6 runs.
  The owner then installed it: the program differs from the tested one only by Tauri's 3-byte installer marker, its
  Chrome file lists both IDs, and `hello` works for both. Then both
  Windows files in release `v0.1.0` were replaced with the owner's OK, using the saved GitHub login, and the public
  downloads matched. Notes and checks were pushed. The owner will do the Chrome Web Store step on the Mac.

- **2026-12-29, late night (Mac):** added captions to Shorts 5 to 8; posted 7 and 8 on YouTube and X and checked
  both on the public pages. The sound was not listened to. Both are saved in the archive folder. The website footer now says "Orcun Koral Iseri" (live).
  The owner moves to Windows next; Instagram and TikTok follow on 2026-12-30.

- **2026-12-29 (Chrome store draft):** the owner paid the store fee and filled in a draft (item ID
  `ielfefcfefnjceipiopmmdcjhgajocmp`). The Mac app accepts that ID since `92ff184` and is public. **Before the add-on
  goes public, build and publish the Windows app from this code: the current Windows download does not know the
  ID.** Store package, pictures and texts are in `dist-release/chrome-store/`; the package has no "key". The
  privacy page is `privacy.html`. Website prices follow the language (pound, lira, euro). T08 passed on the second
  run: T03a uses random text, and about 1 French sample in 60 falls just under 95% (often "îlot"); the old and new
  apps gave identical results on 60 samples. Contact email verified. Next: see "Now" at the top.

- **2026-12-29 (hidden menu fixed and published):** over a full-screen app the Shot Button's menu opened out
  of sight. macOS had stuck the reused panels on one desktop; setting their behavior again did not help, a new
  panel did. The menu and preview are now made anew each time (`4bc51c3`), and the Shot Button repairs itself on a
  desktop change (that repair could not be triggered in a test). What first sticks a panel is unknown. T08 passed.
  Chrome still loaded the add-on from the old `pdf_software` folder; the owner loaded it again from
  `extension/` and Cmd+P works. Next: Chrome Web Store (owner pays the one-time fee; a store ID that differs
  must be added to the app's allowed list), then Windows updates, then Android.

- **2026-12-29 (macOS version finished and published):** the build of `9769f12` (button fix plus PDF highlight
  fix) was tested, installed and made the public Mac download; its public SHA-256 was checked. The saved
  GitHub login was used for the upload under the owner's "finish macOS". Later the same day the
  full `T08` then passed on the third run, and the notes were committed and pushed.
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
