# IMP re-check prompt: supervise Android milestone fixes (post-audit)

Use: open a fresh session with Claude Code (Plan / read-only mode) inside this repository on branch
`android-milestone`, and paste the prompt block below verbatim. This prompt performs an
independent, read-only follow-up IMP audit of all 12 fixes from
`docs/plan/android-imp-result-claude.md`, plus the real Android 10 (API 29) `MediaProvider` defect
discovered and fixed during multi-API emulator testing, and saves the report to
`docs/plan/android-imp-recheck-result-claude.md`.

````text
Use the imp-supervisor-review skill (if installed; otherwise follow the report format below) to
perform an independent, read-only follow-up IMP build audit of the Android milestone fixes on branch
`android-milestone` of PandaShot, and save your report to
`docs/plan/android-imp-recheck-result-claude.md`.

ROLE AND TIMING
You are the independent, read-only IMP supervisor conducting a follow-up re-audit. In the first
audit (`docs/plan/android-imp-result-claude.md`), Claude returned **AMBER** with 12 findings
(P0 #1–3, P1 #4–10, P2 #11–12). Antigravity reproduced baseline failures against the unfixed build,
implemented all 12 fixes, uncovered and resolved an additional AOSP Android 10 (`API 29`)
`MediaProvider` defect during real API 29 emulator testing, re-ran Rust/Kotlin tests and automated
suites across Android 15 (`API 35`), Android 11 (`API 30`), and Android 10 (`API 29`) emulators,
and repackaged the signed release APK and AAB. Nothing has been committed, pushed, or merged into
`main`, and `index.html` has not been touched.

Do not flatter the fixes. Hunt actively for:
- incomplete fixes or remaining edge cases in any of the 12 original findings,
- regressions introduced by `MainViewModel`, per-Shot locking, `MediaStoreSaver` backup/recovery,
  `ImageMetadata` D50 ICC validation, `CropOverlayScreen` gesture handling, or Android 10
  `MediaStore.Downloads` switching,
- any leak of debug-only components (`DebugTestActivity`, `TestSafDocumentsProvider`) or permissions
  into release builds,
- any remaining false-green automated checks or repo hygiene issues.

PROJECT
PandaShot is a free, open-source (GPL-3.0) screenshot tool whose output is a pixel-exact,
searchable PDF instead of an image. This milestone delivers the Android 10+ (`minSdk 29`,
`targetSdk 35`) app with zero floating overlay button, zero `INTERNET` permission, zero Google Play
Services, and zero mandatory runtime permissions — integrating with Android's built-in screenshot
workflow (`Share -> PandaShot`, System Photo Picker, Quick Settings tile, and in-app whole-pixel
Area Shot crop) plus English/Turkish/French UI and offline Tesseract text recognition.

READ (in order)
1. Previous IMP audit & project docs:
   - docs/plan/android-imp-result-claude.md
   - docs/plan/android-milestone.md
   - docs/plan/android-owner-checklist.md
2. Native RGB-to-PNG JNI addition:
   - android/rust-jni/src/lib.rs
   - android/app/src/main/java/org/pandashot/android/core/NativeCore.kt
3. Core Android Kotlin fixes (under `android/app/src/main/java/org/pandashot/android/`):
   - MainActivity.kt, MainViewModel.kt
   - core/UiMessage.kt, core/IccValidator.kt, core/ImageMetadata.kt, core/DeletePolicy.kt,
     core/MediaStoreSaver.kt, core/ShotProcessor.kt, core/ShotRepository.kt, core/CropMath.kt
   - ocr/OcrClient.kt
   - ui/PandaShotTheme.kt, ui/ShotPreviewScreen.kt, ui/CropOverlayScreen.kt, ui/SettingsScreen.kt
4. Localized strings & manifests:
   - android/app/src/main/res/values/strings.xml, values-tr/strings.xml, values-fr/strings.xml
   - android/app/src/main/AndroidManifest.xml, android/app/src/debug/AndroidManifest.xml
5. Debug test harness & Kotlin unit tests:
   - android/app/src/debug/java/org/pandashot/android/TestSafDocumentsProvider.kt
   - android/app/src/debug/java/org/pandashot/android/DebugTestActivity.kt
   - android/app/src/test/java/org/pandashot/android/CropMathTest.kt, DeletePolicyTest.kt,
     IccValidatorTest.kt, ImageMetadataTest.kt
6. Upgraded automated checks & repo hygiene:
   - checks/android_test_helpers.py
   - checks/android_t01_app.py, android_t02_pdf.py, android_t03a_ocr.py,
     android_t03b_searchable_pdf.py, android_t04_share_shot.py, android_t05_areashot.py,
     android_t06_preview_actions.py, android_t07_settings_i18n.py, android_t08_release.py
   - .gitignore
7. Read-only git checks:
   - `git status`
   - `git ls-files -o --exclude-standard`
   - `git diff --name-only index.html`
   - `git diff main --stat`

RED LINES
- Read only (except saving your final audit report to
  `docs/plan/android-imp-recheck-result-claude.md`). Do NOT edit source code, install, build,
  commit, push, or delete anything.
- Do NOT open, read, describe, or upload any private sample files (e.g. `PandaShot_private_samples/`
  or `samples-private/` if present).
- Do not include personal details, keystore passwords, or machine credentials in your report.
- Verify Android / MediaProvider / SAF / Compose / ICC API claims against public documentation or
  AOSP source when unsure, and cite the source; send no project code to external websites.

FACTS OBSERVED AFTER FIXES (2026-12-31)
- Baseline failures reproduced on the unfixed build before applying fixes:
  - Finding 2: `ACTION_SEND` + double rotation + dark/light toggle created **5 duplicate PDFs**.
  - Finding 3: Display P3 lossless WebP had `max_channel_diff=60` (`[240,0,121]` vs `[220,40,120]`);
    CMYK JPEG attached a CMYK `/ICCBased` profile instead of `/DeviceRGB`.
  - Finding 7: System Back from Settings exited PandaShot instead of returning to Home.
  - Finding 12: 14 untracked `.idea/` and `spike/android-trial/` binary/local files present.
- Additional Android 10 (API 29) platform defect caught during real API 29 emulator runs:
  - In AOSP Android 10 (`android-10.0.0_r47` `MediaProvider.java`), `MediaStore.Files` entries in
    `Documents/` (`MEDIA_TYPE_NONE`, `IS_DOWNLOAD=0`) reject `DISPLAY_NAME` updates
    (`updateInternal` lines 4646–4654: `IllegalArgumentException: Movement ... which isn't part of
    well-defined collection not allowed`) and omit `deleteIfAllowed()` in `deleteInternal()`,
    leaving physical files orphaned on disk after `ContentResolver.delete()`.
  - Fix: `MediaStoreSaver.defaultRelativePath()` / `defaultCollectionUri()` now use
    `MediaStore.Downloads` (`Download/PandaShot`) on API 29 (where `IS_DOWNLOAD=1` enables native
    atomic rename and physical file deletion with zero storage permissions) while keeping
    `MediaStore.Files` (`Documents/PandaShot`) on API 30–35; `SettingsScreen` displays the active
    default folder dynamically.
- Debug test harness portability: `DebugTestActivity` writes test results/exports to internal
  `filesDir` read via binary-safe `adb exec-out run-as org.pandashot.android` (since Android 11
  FUSE Scoped Storage blocks `adb shell` access to `/sdcard/Android/data/<pkg>/files/`). Zero
  debug components or permissions appear in the release APK.
- Automated tests observed passing after all fixes:
  - Rust: `crates/pandashot-core` `cargo test` **5/5 PASS**; desktop `src-tauri` `cargo test`
    **36/36 PASS**.
  - Kotlin unit tests (`./gradlew testDebugUnitTest`): `CropMathTest`, `DeletePolicyTest`,
    `IccValidatorTest`, `ImageMetadataTest` **PASS**.
  - **Android 15 (`pandashot_api35`, API 35):**
    - `AT00`: all Android trial checks passed (only its pre-`AT01` `git diff src-tauri/` guard
      flagged `AT01`'s `crates/pandashot-core` extraction).
    - `AT01`, `AT02` (P3 JPEG + EXIF 90 CW `max_channel_diff=0`, sRGB JPEG `max_channel_diff=0`,
      CMYK JPEG `/DeviceRGB`, P3 WebP 0 pixel diffs + ICC=536B), `AT03a` (EN/TR/FR 98.39–100%,
      scrolling 94.44%, asymmetric boxes 96.55%, 20.25s kill), `AT03b` (all 10 checks incl. OCR
      kill-before-send, Stage-2 write-fault restore, Stage-2 process-kill startup recovery,
      unsaved rename-during-OCR, separate OCR queue `rename=14ms, 2nd_save=38ms`), `AT04`
      (fresh-install `ACTION_SEND` + double rotation + theme toggle = 1 PDF, Preview stayed open),
      `AT05` (real finger swipe `diff=0px`, corner handle drag `200x200 -> 245x245`, exact green P3
      pixel `(59,200,60)`, Back cancels cleanly), `AT06` (real Delete -> MediaStore Trash
      `IS_TRASHED=1`, BackHandler, SAF folder lifecycle, Rename, Save As), `AT07` (EN/TR/FR @ 360 dp
      all 5 screens, localized errors, dark mode `luma=19.0`, unsaved recovery, corrupted settings),
      and `AT08` (final release APK Airplane Mode + real Delete -> Trash) **ALL PASS**.
    - Visual inspection of captured dark-mode Home and Preview screenshots on API 35 confirmed dark
      surfaces (`#111413`) and legible light status-bar and navigation-bar icons.
  - **Android 11 (`pandashot_api30`, API 30):**
    - `AT01`, `AT02`, `AT03b` (`rename=15ms, 2nd_save=38ms`), `AT04`, `AT05`, `AT06` (real Delete ->
      MediaStore Trash `IS_TRASHED=1` verified), `AT07` (EN/TR/FR @ 360 dp all 5 screens + dark
      mode `luma=19.0`), and `AT08` (final release APK Airplane Mode + real Delete -> Trash)
      **ALL PASS**.
  - **Android 10 (`pandashot_api29`, API 29):**
    - `AT01`, `AT02` (P3 JPEG, sRGB JPEG, CMYK JPEG, P3 WebP 0 diffs), `AT03b` (all 10 checks,
      native MediaStore rename in `8 ms`), `AT04`, `AT05` (real swipe `201x201 diff=0px`, corner
      handle `246x246`, exact P3 pixel), `AT06` (real Delete -> `"Delete permanently?"` dialog +
      physical deletion from `/sdcard/Download/PandaShot/`, SAF lifecycle, Rename, Save As), `AT07`
      (EN/TR/FR locale persistence across restart + 360 dp all 5 screens + dark mode `luma=53.4`),
      and `AT08` (final release APK Airplane Mode + real Delete confirmation dialog) **ALL PASS**.
- Final reproducible signed release artifacts verified by `AT08` on API 29, API 30, and API 35:
  - `dist-release/PandaShot-Android.apk`: `57,280,428` bytes (55 MiB),
    SHA-256 `523ffa764e100206828765f6ff60892d7daedbb20df917c2034a301ee4688f66`
  - `dist-release/PandaShot-Android.aab`: `20,879,256` bytes (20 MiB),
    SHA-256 `303b023cf137e02d407958858cb03804274c443bfc75facf02f3c3637532d049`
- Git hygiene: `git ls-files -o --exclude-standard` has 0 `.idea/`, 0 `spike/android-trial`
  `jniLibs/`/`assets/tessdata/`/`local.properties`, 0 `.keystore`/`.jks`/`.pdf`; `index.html` diff
  is empty.
- NOT TESTED on real hardware:
  - Real physical Android phone (Samsung / Pixel / Xiaomi OEM screenshot Share sheets, scrolling
    screenshots, real Photo Picker, real Quick Settings tile — pending
    `docs/plan/android-owner-checklist.md`).
  - `armeabi-v7a` 32-bit device runtime execution (compiled, 16 KB aligned, and audited with
    `llvm-readelf`, executed only on `arm64-v8a` emulators).
  - Android tablets and Huawei tablets (HarmonyOS / EMUI) — explicitly out of scope (`NOT TESTED`).
  - Real Windows compilation of `src-tauri/` after the `crates/pandashot-core` extraction.

QUESTIONS YOU MUST ANSWER (mapped 1-to-1 to original Findings #1–12)
1. **Finding 1 (Delete / MediaStore Trash & API 29 storage):** Verify `DeletePolicy.kt`,
   `ShotRepository.moveOwnedMediaToTrash`, `ShotPreviewScreen.kt`, `MainViewModel.kt`, and
   `MediaStoreSaver.defaultRelativePath()`/`defaultCollectionUri()`. On API 30+, does tapping Delete
   set `IS_TRASHED=1` with zero silent permanent-delete fallback? On API 29, does using
   `MediaStore.Downloads` (`Download/PandaShot`) cleanly resolve AOSP Android 10's `MediaProvider`
   rename/delete bugs while still prompting before permanent delete? Are there any edge cases (e.g.
   upgrading an existing app from API 29 to 30 or Trash failure fallback)?
2. **Finding 2 (Activity recreation, duplicate saves & ViewModel):** Verify `MainActivity.kt` and
   `MainViewModel.kt`. Can rotation, dark/light toggle, first-launch locale setup, process-recents
   relaunch (`FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY`), or back-to-back `onNewIntent` still duplicate
   saves or lose Preview/Crop state? Check for memory leaks or stale `Activity` references in
   `MainViewModel`.
3. **Finding 3 (Wide-gamut Display P3 JPEG/WebP & ICC matching):** Verify `ImageMetadata.kt`,
   `IccValidator.kt`, `NativeCore.kt`, and `android/rust-jni/src/lib.rs`. Does
   `copyPixelsToBuffer` + `rowBytes` handling + D50-adapted RGB ICC matrix check + sRGB fallback
   correctly handle Display P3 JPEG/WebP, sRGB JPEG, CMYK JPEG, grayscale/8-bit/16-bit/alpha images,
   and all 8 EXIF orientations without subtle stride, premultiplication, or OOM bugs?
4. **Finding 4 (SAF custom folder lifecycle):** Verify `ShotRepository.kt` (`listRecentShots`,
   `renamePdfNoOverwrite`, `deletePermanently`), `MediaStoreSaver.queryExistingTreeDisplayNames`,
   and `TestSafDocumentsProvider.kt`. Are SAF list, collision refusal, new-URI tracking after
   rename, confirmation before delete, and revoked-permission handling complete and safe?
5. **Finding 5 (Separate OCR queue & per-Shot locking):** Verify `MainViewModel.kt` (`ioExecutor`
   vs `ocrExecutor`), `ShotProcessor.kt` (`ActiveShotRegistry`, `withShotLock`, `runStage1` vs
   `runStage2`), and `ShotRepository.kt`. Could any deadlock, missed lock, stale URI after rename,
   or `unsaved/` rename-during-OCR race still occur?
6. **Finding 6 (Crash-safe Stage-2 upgrade & startup recovery):** Verify
   `MediaStoreSaver.upgradePdfIfUnchanged` and `recoverInterruptedUpgrades`. If the app crashes or
   runs out of disk mid-write (before/during/after `"wt"`), is the original Stage-1 PDF guaranteed
   recoverable on failure or next launch, and are backup files always cleaned up?
7. **Finding 7 (`BackHandler` & Crop cleanup):** Verify `MainActivity.kt` `BackHandler` on
   `PREVIEW`, `CROP`, `SETTINGS`, and `LICENSES`, plus `MainViewModel.cleanStaleCacheFiles()`. Does
   Back always navigate cleanly without exiting the app or leaking `crop_ready_*.png` temp files?
8. **Finding 8 (Area Shot EXIF normalization, drag start & corner handles):** Verify
   `ImageMetadata.normalizeImageToUprightPng`, `CropMath.kt`, and `CropOverlayScreen.kt`. Does
   `awaitEachGesture`/`awaitFirstDown` eliminate touch-slop offset, do all 4 corner handles +
   new-drag initiation work accurately at 360 dp and under `enableEdgeToEdge()` insets, and are
   EXIF-rotated JPEGs displayed and cropped in exact upright coordinates?
9. **Finding 9 (OCR IPC crash recovery & stuck UI state):** Verify `OcrClient.kt` (`onBindingDied`,
   `onNullBinding`, `try/catch` around bind/send/parse) and `MainViewModel.kt`. Can ANY IPC death,
   timeout, or parse error still leave `"Reading text..."` stuck on Preview?
10. **Finding 10 (Automated check strength across API 29/30/35):** Audit `checks/android_test_helpers.py`
    and `checks/android_t01_app.py` .. `checks/android_t08_release.py` plus `TestSafDocumentsProvider.kt`.
    Are the upgraded checks genuinely exercising real buttons, real swipes, real pixel comparisons,
    exact PDF counts, and real 360 dp bounds on all 5 screens, or did any false-green loophole
    remain?
11. **Finding 11 (Localized error strings & Dark Mode):** Verify `UiMessage.kt`,
    `values{,-tr,-fr}/strings.xml`, `PandaShotTheme.kt`, and `MainActivity.kt`. Are there any
    remaining hardcoded English user-facing messages, bad TR/FR translations, or dark-mode contrast
    issues (including status/navigation bars under `enableEdgeToEdge()` on API 29–35)?
12. **Finding 12 (Repo hygiene, release security & phone-test readiness):** Verify `.gitignore`,
    `git ls-files -o --exclude-standard`, `src/debug/` isolation (`DebugTestActivity` and
    `TestSafDocumentsProvider` absent from release APK), `index.html` untouched, and state clearly
    whether the build is **GREEN** to proceed to manual testing on the owner's extra Android phone
    (`docs/plan/android-owner-checklist.md`).

REPORT FORMAT
Save your report to `docs/plan/android-imp-recheck-result-claude.md` using a Short Numbered
Checklist with an overall verdict of **GREEN**, **AMBER**, or **RED**:
- **GREEN:** All 12 findings are satisfactorily resolved with no new P0/P1 defects; ready for owner
  manual testing (`docs/plan/android-owner-checklist.md`) and commit.
- **AMBER:** Core fixes are sound; fix the remaining P0/P1 items listed first, then proceed.
- **RED:** A core correctness, security, data-loss, or desktop-regression defect requires rework.

Include:
1. Verdict (**GREEN** / **AMBER** / **RED**) and a 2-sentence executive summary.
2. Any remaining or newly introduced findings (0 if none, at most 12), ranked **P0**, **P1**, or
   **P2**, with exact file path + line numbers, what goes wrong in practice, smallest concrete fix,
   and how to verify it.
3. Concise answers to Questions 1–12 (max 2 sentences each, marking each original finding FIXED /
   PARTIAL / REGRESSED).
4. Anything that could not be verified in read-only mode on this machine.
5. A compact, copy-pasteable **Fix Handoff Prompt** (ONLY if verdict is AMBER or RED).
````

## After the follow-up IMP review

- **GREEN:** Run `docs/plan/android-owner-checklist.md` by hand on your extra Android phone, then
  decide when to commit, push, and publish `dist-release/PandaShot-Android.apk` alongside the Mac
  and Windows releases.
- **AMBER / RED:** Review the remaining findings, hand the Fix Handoff Prompt back to Antigravity,
  re-run the affected checks, and re-package.
