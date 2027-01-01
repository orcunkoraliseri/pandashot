# IMP prompt: full supervision of Android implementation & all demo videos

Use: open a fresh session with your read-only IMP supervisor (Claude Code / OpenCode in Plan or
read-only mode) inside `/Users/orcunkoraliseri/Desktop/PandaShot` on branch `android-milestone`,
and paste the prompt block below verbatim. This prompt conducts an independent, read-only audit of
the **entire Android implementation** (including the Round-2 IMP fixes, the newly added Share Shot
menu, the newly added Home-Screen Widget, shared Rust core, native JNI, release APK/AAB, and
automated checks) **plus visual & UX supervision of all 10 recorded Android demo videos** in
`/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/`.

````text
Use the imp-supervisor-review skill (if installed; otherwise follow the report format below) to
perform an independent, read-only full IMP build and video-UX audit of the Android implementation
on branch `android-milestone` of PandaShot, and save your report to
`docs/plan/android-imp-full-result.md`.

ROLE AND TIMING
You are the independent, read-only IMP supervisor auditing the complete Android milestone and all
recorded demo videos before real-phone testing, commit, and eventual public release.

History to date on `android-milestone`:
1. First IMP audit (`docs/plan/android-imp-result-claude.md`, 2026-12-31): AMBER (12 findings:
   P0 #1–3, P1 #4–10, P2 #11–12) -> all 12 fixed plus an AOSP Android 10 `MediaProvider` defect.
2. Second IMP re-check (`docs/plan/android-imp-recheck-result-claude.md`, 2026-12-31): AMBER
   (10 findings: P1 #1–3, P2 #4–10) -> all 10 fixed plus 2 bonus multi-API bugs, verified across
   API 29/30/35, and committed in `21fcc05` (HEAD is now `1088d09`), **without a third IMP
   sign-off yet**.
3. Today's uncommitted feature wave (2027-01-01, working tree on top of `1088d09`): two major
   user-requested additions built, unit-tested, repackaged into `dist-release/PandaShot-Android.{apk,aab}`,
   and recorded on the Android 15 emulator:
   - **Upgraded Share Shot menu:** bottom sheet with PDF / PNG / JPEG format selector, direct
     Gmail / Email target with prefilled subject & multi-email fallback, direct Google Drive
     target, More apps system chooser, Copy recognized OCR text (`PdfTextExtractor`), and clean
     `FileProvider` filenames staged in `cacheDir/exports/s_<ts>/`.
   - **Home-Screen Widget (`PandaShot Quick Actions`):** `5 x 2` full-width Material 3 layout with
     automatic compact 1-row fallback (`< 130dp`) and matching `previewLayout`, one-time SAF
     Screenshots folder link (`OPEN_DOCUMENT_TREE` pre-opened to `primary:Pictures/Screenshots`),
     1-tap `Convert Latest` with smart filename cleanup (`ScreenshotsFolderHelper`), `Pick Shot`,
     `Latest saved` tap-to-open and direct Share icon, Settings widget card, and EN/TR/FR strings.
4. **10 recorded Android demo videos** exist at
   `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/` covering both core features (`01`–`07`)
   and the new browser-receipt, Share Shot menu, and Home-Screen Widget flows (`08`–`10`).

Nothing from today's Share Shot / Widget wave has been committed, pushed, uploaded to public
releases, or merged into `main`, and `index.html` has not been touched.

Do NOT flatter the code or the videos. Hunt actively for:
- incomplete Round-2 fixes or regressions introduced by today's edits,
- subtle Android 10–15 (`minSdk 29` to `targetSdk 35`) edge cases in the Share Shot menu,
  `FileProvider`, `<queries>`, `PdfTextExtractor`, `PandaShotWidgetProvider`, and
  `ScreenshotsFolderHelper`,
- OEM real-phone pitfalls (Samsung / Pixel / Xiaomi screenshot folder paths, launchers, missing
  Gmail/Drive apps, dark/light themes, localized screenshot filenames, R8/ProGuard stripping),
- concurrency, crash-recovery, memory/OOM, or privacy/permission/network leaks,
- desktop macOS/Windows regressions from `crates/pandashot-core/`,
- weak or missing automated tests (especially for today's new features and multi-API coverage),
- visual glitches, layout clipping, confusing UX flows, bad translations, or truthfulness gaps
  visible in any of the 10 demo videos.

PROJECT
PandaShot is a free, open-source (GPL-3.0) screenshot tool whose output is a pixel-exact,
searchable PDF instead of an image. The Android app (`org.pandashot.android`, `minSdk 29`,
`targetSdk 35`, `arm64-v8a` + `armeabi-v7a`, 16 KB ELF aligned) runs 100% offline with zero
`INTERNET` permission, zero Google Play Services, zero floating overlay / `MediaProjection` /
`AccessibilityService`, and zero mandatory runtime permissions.

READ AND INSPECT (in order)

1. Project plans, prior IMP reports & checklists:
   - `GLOSSARY.md`
   - `docs/plan/android-milestone.md`
   - `docs/plan/android-imp-result-claude.md`
   - `docs/plan/android-imp-recheck-result-claude.md`
   - `docs/plan/android-owner-checklist.md`
   - `Prompts/manager_prompt_RESUME.md` (Android section)

2. Shared Rust core & desktop non-regression:
   - `crates/pandashot-core/Cargo.toml`, `crates/pandashot-core/src/{lib,image_io,pdf_writer,ttf_glyphless,naming,ocr}.rs`
   - `src-tauri/Cargo.toml`, `src-tauri/src/{image_io,pdf_writer,ttf_glyphless,naming}.rs`,
     `src-tauri/src/ocr/{mod,tesseract}.rs`

3. Native JNI, build & packaging scripts:
   - `android/rust-jni/Cargo.toml`, `android/rust-jni/src/lib.rs`
   - `android/ocr-jni/pandashot_ocr_jni.cpp`
   - `scripts/build-rust-android.sh`, `scripts/build-tesseract-android.sh`,
     `scripts/make-android-keystore.sh`, `scripts/build-android.sh`, `scripts/package-android.sh`

4. Gradle, manifests, ProGuard/R8, branding & XML resources:
   - `android/branding.properties`, `android/settings.gradle.kts`, `android/build.gradle.kts`,
     `android/gradle.properties`, `android/app/build.gradle.kts`, `android/app/proguard-rules.pro`
   - `android/app/src/main/AndroidManifest.xml`, `android/app/src/debug/AndroidManifest.xml`
   - `android/app/src/main/res/xml/file_paths.xml`,
     `android/app/src/main/res/xml/pandashot_widget_info.xml`
   - `android/app/src/main/res/layout/widget_pandashot.xml`,
     `widget_pandashot_compact.xml`, `widget_pandashot_preview.xml`
   - `android/app/src/main/res/values/colors.xml`, `values-night/colors.xml`
   - `android/app/src/main/res/drawable/widget_bg_*.xml`, `ic_widget_*.xml`
   - `android/app/src/main/res/values/strings.xml`, `values-tr/strings.xml`, `values-fr/strings.xml`

5. Complete Android Kotlin implementation (under `android/app/src/main/java/org/pandashot/android/`):
   - Entry & state (modified today): `MainActivity.kt`, `MainViewModel.kt`
   - New Share & Widget core (uncommitted): `core/ShareHelper.kt`, `core/PdfTextExtractor.kt`,
     `core/ScreenshotsFolderHelper.kt`, `ui/ShareSheet.kt`, `widget/PandaShotWidgetProvider.kt`
   - Core engine (includes Round-2 fixes + today's hooks): `core/AppRuntime.kt`,
     `core/AppSettings.kt`, `core/CropMath.kt`, `core/DeletePolicy.kt`, `core/IccValidator.kt`,
     `core/ImageMetadata.kt`, `core/MediaStoreSaver.kt`, `core/NamingHelper.kt`,
     `core/NativeCore.kt`, `core/ShotProcessor.kt`, `core/ShotRepository.kt`,
     `core/UiMessage.kt`, `core/UnsavedRecovery.kt`
   - Isolated OCR & Quick Settings tile: `ocr/NativeOcr.kt`, `ocr/OcrClient.kt`,
     `ocr/OcrService.kt`, `tile/QuickShotTileService.kt`
   - Compose UI: `ui/PandaShotTheme.kt`, `ui/CropOverlayScreen.kt`, `ui/ShotPreviewScreen.kt`,
     `ui/SettingsScreen.kt`

6. Unit tests, debug harness & automated check suite:
   - `android/app/src/test/java/org/pandashot/android/{CropMathTest,DeletePolicyTest,IccValidatorTest,ImageMetadataTest,ViewModelLogicTest,PdfTextExtractorTest,ShareHelperTest,ScreenshotsFolderHelperTest}.kt`
   - `android/app/src/debug/java/org/pandashot/android/{DebugTestActivity,TestSafDocumentsProvider}.kt`
   - `checks/run-android.sh`, `checks/android_test_helpers.py`,
     `checks/android_t00_trial.py` .. `checks/android_t08_release.py`
   - `README.md`, `THIRD_PARTY.md`, `.gitignore`

7. Read-only git & release artifact inspection:
   - `git status`, `git diff`, `git ls-files -o --exclude-standard`
   - `git diff main -- index.html`, `git diff main --stat`
   - Verify SHA-256, signature, manifest, and debug-component absence on
     `dist-release/PandaShot-Android.apk` and `dist-release/PandaShot-Android.aab`

8. ALL 10 recorded Android demo videos & guide (exact full paths):
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/README.txt`
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/01_Share_and_Preview.mp4` (3,002,441 B, ~23.3s — Share receipt -> offline OCR 54 words -> preview, Rename, Share)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/02_Area_Shot_Crop.mp4` (518,993 B, ~18.6s — Area Shot drag handle crop around booking card -> searchable PDF)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/03_Settings_and_Languages.mp4` (1,013,104 B, ~28.3s — Settings live switch: English, Turkce, Francais)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/04_Turkish_Dark_OCR.mp4` (166,737 B, ~3.7s — Dark-mode Turkish invoice OCR)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/05_French_OCR_and_Save_As.mp4` (1,191,092 B, ~29.0s — French note OCR + Save As formats)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/06_Rename_and_Delete.mp4` (1,677,588 B, ~24.8s — Renaming a saved shot + Android Trash/Delete prompt)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/07_New_Shot_Picker_and_Recent.mp4` (1,375,439 B, ~25.5s — Recent Shots list, New Shot photo picker, crop-before-saving toggle)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/08_Browser_Receipt_to_PandaShot.mp4` (2,565,632 B, ~16.9s — Browser receipt -> normal screenshot -> Share -> PandaShot PDF)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/09_New_Share_Menu_Gmail_Drive.mp4` (6,552,124 B, ~38.0s — Upgraded Share Shot menu: PDF/PNG/JPEG, Gmail/Email, Drive, Copy text, filename)
   - `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/10_Home_Screen_Widget.mp4` (8,511,880 B, ~44.1s — Home-screen widget: Settings pin, link Screenshots once, 1-tap Convert Latest, direct Share button)

VIDEO INSPECTION PROTOCOL
- Inspect EVERY one of the 10 videos visually (start, key transitions, dialogs, end state).
- If your toolset reads `.mp4` files natively, inspect frames directly. Otherwise (note `ffmpeg` is
  not installed on default PATH on this Mac), extract sampled PNG frames into a temporary folder
  under `/tmp/pandashot_imp_frames/` using a small read-only Swift `AVFoundation`
  (`AVAssetImageGenerator`) one-liner and inspect those PNGs, then clean `/tmp/pandashot_imp_frames/`
  or leave the repo and Desktop untouched.
- Never claim a video passed if you could not inspect its frames; list any uninspected video in
  "Not verified".

RED LINES
- Read only (except saving your final audit report to `docs/plan/android-imp-full-result.md` and
  optional temporary frame extraction under `/tmp/`). Do NOT edit source code, build, install,
  commit, push, upload, or delete anything in `/Users/orcunkoraliseri/Desktop/PandaShot` or
  `/Users/orcunkoraliseri/Desktop/PandaShot_Android_Demos/`.
- Do NOT open, read, describe, or upload any private sample files (e.g. `PandaShot_private_samples/`
  or `samples-private/` if present).
- Never include personal credentials, keystore passwords, or secrets in your report.
- Verify Android / AOSP / MediaProvider / SAF / AppWidget / FileProvider / Compose / ICC API claims
  against public docs or AOSP source when unsure, citing the source; never send project code to
  external websites.

OWNER DECISIONS (do not reopen unless a technical defect makes one impossible)
- Zero floating Shot Button / `SYSTEM_ALERT_WINDOW` / `MediaProjection` / `AccessibilityService`,
  zero `INTERNET` permission, zero `READ_MEDIA_IMAGES` / `READ_EXTERNAL_STORAGE`, zero Google Play
  Services.
- Android 10+ (`minSdk 29`, `targetSdk 35`), `arm64-v8a` + `armeabi-v7a`, 16 KB ELF aligned.
- Delivery: direct-download signed APK (`dist-release/PandaShot-Android.apk`) plus Play-ready AAB
  (`dist-release/PandaShot-Android.aab`).
- Default save folder: `Documents/PandaShot` (API 30+) and `Download/PandaShot` (API 29), with API
  30+ listing prior Android 10 `Download/PandaShot` PDFs; optional SAF custom folder + `unsaved/`
  recovery.
- Languages: English, Turkish, French (live UI switching + matching Tesseract `-l` priority).
- `main` and `index.html` remain untouched until real-phone testing passes.

FACTS OBSERVED & KNOWN TESTING GAPS (2027-01-01)
- Prior baseline (2026-12-31, commit `21fcc05`, before today's Share menu + Widget wave):
  - All 10 Round-2 findings + 2 bonus multi-API bugs fixed; all 4 Finding-9 negative mutation proofs
    caught and restored; full `AT01`–`AT08` (27/27 runs) passed across API 29, API 30, and API 35.
- Verification run AFTER today's Share Shot menu & Home-Screen Widget additions (2027-01-01, exact
  current working tree):
  - `./gradlew testDebugUnitTest testReleaseUnitTest` (all 8 unit test suites including
    `PdfTextExtractorTest`, `ShareHelperTest`, `ScreenshotsFolderHelperTest`) -> PASS.
  - `checks/run-android.sh AT06` on Android 15 (`emulator-5554`, API 35) -> PASS.
  - `checks/run-android.sh AT08` on Android 15 (`emulator-5554`, API 35) -> PASS:
    - `dist-release/PandaShot-Android.apk`: `57,468,741` bytes,
      SHA-256 `7dc9e20627f07f46e9f1b9aebe0b92cd1a1e070f1b26e004c4de9a66b444c2e7`
    - `dist-release/PandaShot-Android.aab`: `20,951,494` bytes,
      SHA-256 `9f7f9bf861e7a1cf2699a6c367346b8f800faa8d462ac5de3d11a31d5e5a2097`
    - `apksigner` PASS; manifest ONLY `org.pandashot.android.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`;
      2 DEX files zero-network/zero-Play-Services PASS; 6 native libs 16 KB ELF PASS; Airplane-Mode
      Display P3 & scrolling PDF PASS; desktop `src-tauri` 36/36 PASS; `index.html` untouched.
  - Custom live emulator E2E scripts on API 35 exercised browser-to-PandaShot share, Share Sheet
    (PDF/PNG/JPEG, Copy text, Email/Drive rows, filename), and Home-Screen Widget (Settings pin,
    first-time SAF link to `Pictures/Screenshots`, 1-tap Convert Latest, widget update, direct
    Share button), producing videos `08`, `09`, and `10`.
- **EXPLICITLY NOT YET TESTED ON TODAY'S CODE:**
  - `AT01`–`AT05` and `AT07` have NOT been re-run since adding the Share menu & Widget.
  - Android 10 (`API 29`) and Android 11 (`API 30`) emulators have NOT been re-run since adding the
    Share menu & Widget (`<queries>`, `FileProvider`, `ClipData`, `PandaShotWidgetProvider`,
    `requestPinAppWidget`, `EXTRA_INITIAL_URI`, compact layout).
  - No permanent automated `checks/android_t*.py` checks cover Share Sheet, `PdfTextExtractor`, or
    Home-Screen Widget yet.
  - Real physical Android phone (Samsung/Pixel/Xiaomi OEM launchers, `DCIM/Screenshots` vs
    `Pictures/Screenshots`, real Gmail & Google Drive apps, HEIC photos), `armeabi-v7a` 32-bit
    runtime, Android/Huawei tablets, and real Windows compilation of `src-tauri/` remain NOT TESTED.
  - `docs/plan/android-owner-checklist.md`, `docs/plan/android-milestone.md`, and
    `Prompts/manager_prompt_RESUME.md` have NOT yet been updated for Share Sheet & Widget.

QUESTIONS YOU MUST ANSWER
1. **Round-2 IMP re-check closure (`P1 #1–#3`, `P2 #4–#10` + 2 bonus bugs):** Verify every finding
   in `docs/plan/android-imp-recheck-result-claude.md` is genuinely fixed in the current tree
   (`AppRuntime`, `upgradeLock`, `probeUriExistence`/`fd.sync()`, per-Shot lock coverage, ICC tone
   curves, crop grab-offset & `systemGestureExclusion`, `closePreview`/`cropReturnScreen`, startup
   temp/orphan cleanup, streaming row-block decode & error notices, hardened checks, API 30+
   `Download/PandaShot` listing) with no regressions from today's edits.
2. **Upgraded Share Shot menu & `FileProvider` (`ShareHelper.kt`, `ShareSheet.kt`,
   `AndroidManifest.xml`, `file_paths.xml`, `MainViewModel.kt`, `ShotPreviewScreen.kt`):** Audit
   locking during Stage-2 OCR upgrade, `cacheDir/exports/s_*` staging/pruning/startup cleanup,
   filename sanitization, `ClipData` + `FLAG_GRANT_READ_URI_PERMISSION`, `EXTRA_INITIAL_INTENTS`
   behavior on API 29–35, `<queries>` package visibility compliance, missing Gmail/Drive/email-app
   handling, and UX if user taps Share while Stage-2 OCR is still running.
3. **PDF OCR text extraction (`PdfTextExtractor.kt`):** Audit `extractFromUri` / `extractFromBytes`
   for OOM / large-PDF memory safety (reading whole PDF into `ByteArray`), `/FlateDecode` zip-bomb
   or malformed-stream safety, UTF-16BE / surrogate pairs / Turkish & French diacritics, line-break
   reconstruction (`Tm` heuristics), Stage-1 (no text) vs Stage-2 vs non-PandaShot PDFs, and
   whether `extractFromUri` should take the per-Shot lock while Stage-2 is upgrading!
4. **Home-Screen Widget lifecycle, intents & concurrency (`PandaShotWidgetProvider.kt`,
   `MainActivity.kt`, `MainViewModel.kt`):** Audit `goAsync()` + `AppRuntime.ioExecutor` (10s
   broadcast timeout risk on slow storage or behind long `ioExecutor` work), `lastRenderKey`
   staleness across theme/resize/language/process restarts, `PendingIntent` flags & request codes,
   `FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY` / rotation / re-delivery guards for `EXTRA_WIDGET_ACTION`,
   `EXTRA_OPEN_SHOT_URI`, and `EXTRA_OPEN_SHOT_SHARE`, multi-task interference, dark/light colors,
   EN/TR/FR `localizedContext` updates, and responsive layout (`5 x 2` vs `< 130dp` compact) on
   4-column and 5-column OEM launchers.
5. **Screenshots folder discovery & 1-tap `Convert Latest` (`ScreenshotsFolderHelper.kt`,
   `AppSettings.kt`, `MainViewModel.kt`, `SettingsScreen.kt`):** Audit SAF `OPEN_DOCUMENT_TREE`,
   `primary:Pictures/Screenshots` vs OEM paths (Samsung/Xiaomi `DCIM/Screenshots`), revoked SAF
   permission recovery, hidden/pending/trashed/0-byte/non-image filtering, `cleanScreenshotTitle`
   regex edge cases (including localized Turkish/French/OEM screenshot names), tapping `Convert
   Latest` twice on the same screenshot, and interaction with `Crop before saving`.
6. **Core PDF exactness, ICC, Area Shot crop, `:ocr` isolation & crash recovery:** Audit
   `crates/pandashot-core/`, `android/rust-jni/`, `android/ocr-jni/`, `ImageMetadata.kt`,
   `IccValidator.kt`, `CropOverlayScreen.kt`, `OcrClient.kt`, `OcrService.kt`, `ShotProcessor.kt`,
   `MediaStoreSaver.kt`, `UnsavedRecovery.kt`, and `ShotRepository.kt` for any remaining defect.
7. **Android 10 (API 29) through Android 15 (API 35) compatibility:** Check every API-gated path,
   especially today's new Share Shot & Widget code (`DocumentsContract.EXTRA_INITIAL_URI`,
   `AppWidgetManager.requestPinAppWidget`, `targetCellWidth`/`targetCellHeight`/`previewLayout` on
   API 29–30, `queryIntentActivities`, `FileProvider`, `MediaStore.Downloads` vs `MediaStore.Files`,
   `QuickShotTileService`).
8. **Security, privacy, zero-permission guarantee, R8/ProGuard & licensing:** Verify
   `AndroidManifest.xml` (including `<queries>` and exported `PandaShotWidgetProvider` receiver),
   release APK manifest/DEX/16 KB ELF, `proguard-rules.pro` (could R8 minify/strip anything needed
   by widget, Share, or JNI?), `src/debug/` isolation, and GPL-3.0 / `THIRD_PARTY.md` compliance.
9. **Localization (EN / TR / FR) & 360 dp responsive UI:** Audit all 3 `strings.xml` files
   (especially the 49 newly added lines per locale), dark-mode contrast, widget button/badge text
   truncation in Turkish & French at 360 dp and compact height, Share Sheet fit on 360 dp phones,
   and Settings widget section clarity.
10. **Shared Rust core & desktop non-regression:** Verify `crates/pandashot-core/` and `src-tauri/`
    have no macOS/Windows compile or behavior regressions and `index.html` is untouched.
11. **Automated test coverage & false-green audit:** Review `checks/android_t00_trial.py` ..
    `android_t08_release.py` and the 8 Kotlin unit test files; specify which checks must be re-run
    across API 29/30/35 and what new automated checks should be added for Share Sheet & Widget.
12. **Video supervision — Core features (`01` through `07`):** Inspect every video from
    `01_Share_and_Preview.mp4` to `07_New_Shot_Picker_and_Recent.mp4`. Report visual quality,
    layout/clipping/contrast, OCR & language accuracy, UX friction, and any flaw (including whether
    `04_Turkish_Dark_OCR.mp4` at ~3.7s is too brief or cut off).
13. **Video supervision — New browser, Share menu & Widget flows (`08`, `09`, `10`):** Inspect
    `08_Browser_Receipt_to_PandaShot.mp4`, `09_New_Share_Menu_Gmail_Drive.mp4`, and
    `10_Home_Screen_Widget.mp4` closely. Evaluate real-user tap count, clarity of dialogs, widget
    layout/spacing/readability/filenames, Share Sheet layout & copy-text/Gmail/Drive UX, and flag
    any visual glitch, confusing step, or mismatch with the actual shipped code.
14. **Release readiness, repo hygiene & doc drift:** Check `git status`, untracked files, stale
    docs (`docs/plan/android-owner-checklist.md`, `docs/plan/android-milestone.md`,
    `Prompts/manager_prompt_RESUME.md`), and state clearly whether the current signed APK is
    **GREEN** for private real-phone testing and commit on `android-milestone` (or exact P0/P1
    blockers first).

REPORT FORMAT
Save your report to `docs/plan/android-imp-full-result.md` using a Short Numbered Checklist with an
overall verdict of **GREEN**, **AMBER**, or **RED**:
- **GREEN:** Full Android implementation (Round-2 fixes + Share Shot + Home-Screen Widget) and all
  10 demo videos pass with no P0/P1 blockers; ready for real-phone testing and commit.
- **AMBER:** Core architecture is solid; fix the listed P0/P1 items and re-verify before release.
- **RED:** A core correctness, security, privacy, data-loss, or desktop-regression defect requires
  rework.

Include:
1. Verdict (**GREEN** / **AMBER** / **RED**) and a 2-sentence executive summary.
2. Ranked findings (at most 15 across code, tests, docs, and videos), tagged **P0** (must fix
   before release), **P1** (fix before real-phone/public release), or **P2** (follow-up/polish),
   each with exact file path + line numbers (or exact video filename + timestamp), what goes wrong
   in practice, smallest concrete fix, and how to verify it.
3. Concise answers to Questions 1–14 (max 3 sentences each, linking to finding numbers).
4. **Per-Video Scorecard (`01`–`10`):** one short row/bullet per video stating inspection method,
   visual/UX verdict, and any timestamped issue.
5. Anything that could not be verified in read-only mode on this machine (explicitly noting whether
   all 10 videos were visually inspected).
6. A compact, copy-pasteable **Fix Handoff Prompt** (ONLY if verdict is AMBER or RED).
````

## After the full IMP review

- **GREEN:** Upload `dist-release/PandaShot-Android.apk` to your private test folder, run the
  updated owner phone checklist on your Android phone, and decide when to commit and merge.
- **AMBER / RED:** Choose which findings to fix, hand the Fix Handoff Prompt back to Antigravity,
  re-run the required tests across Android 10 / 11 / 15, and re-package.
