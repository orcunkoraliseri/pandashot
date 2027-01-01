# IMP prompt: supervise the Android milestone implementation

Use: open a fresh session with another LLM (Claude, Codex, DeepSeek, or OpenCode in Plan /
read-only mode) inside this repository on branch `android-milestone`, and paste the prompt block
below verbatim. This prompt performs an independent, read-only build audit of the completed Android
implementation, shared Rust core extraction (`crates/pandashot-core`), bundled isolated `:ocr`
Tesseract service, EN/TR/FR localization, and signed release packaging.

````text
Use the imp-supervisor-review skill (if installed; otherwise follow the report format below) to
perform an independent, read-only IMP build audit of the Android milestone implementation on branch
`android-milestone` of PandaShot.

ROLE AND TIMING
You are the independent, read-only IMP supervisor. Antigravity implemented and verified the native
Android app (`org.pandashot.android`), extracted the shared pure-Rust PDF/image/naming core into
`crates/pandashot-core/`, compiled static NDK Tesseract 5.5.0 in an isolated `:ocr` process for
`arm64-v8a` and `armeabi-v7a`, wired EN/TR/FR UI & offline OCR, built signed release APK and
Play-ready AAB artifacts, and ran `AT00`–`AT08` automated checks on an Android 15 `arm64-v8a`
emulator on branch `android-milestone`. Nothing has been committed, pushed, or merged into `main`,
and the live website (`index.html`) has not been touched. Do not flatter the build. Hunt actively
for real bugs, subtle Android 10–15 edge cases, desktop macOS/Windows compile regressions from
`crates/pandashot-core` extraction, two-stage race conditions, translation or 360 dp layout issues,
weak or false-green automated checks, privacy/network/permission leaks, and license or packaging
mistakes.

PROJECT
PandaShot is a free, open-source (GPL-3.0) screenshot tool whose output is a pixel-exact,
searchable PDF instead of an image. This milestone delivers the Android 10+ (`minSdk 29`,
`targetSdk 35`) app with zero floating overlay button, zero `INTERNET` permission, zero Google Play
Services, and zero mandatory runtime permissions — integrating directly with Android's built-in
screenshot workflow (`Share -> PandaShot`, System Photo Picker, Quick Settings tile, and in-app
whole-pixel Area Shot crop) plus English/Turkish/French UI and offline text recognition.

READ (in order)
1. GLOSSARY.md
2. docs/plan/android-milestone.md, docs/plan/android-t00-results.md,
   docs/plan/android-owner-checklist.md
3. Prompts/manager_prompt_RESUME.md
4. Shared Rust core & desktop integration:
   - crates/pandashot-core/Cargo.toml, crates/pandashot-core/src/lib.rs,
     crates/pandashot-core/src/image_io.rs, crates/pandashot-core/src/pdf_writer.rs,
     crates/pandashot-core/src/ttf_glyphless.rs, crates/pandashot-core/src/naming.rs,
     crates/pandashot-core/src/ocr.rs
   - src-tauri/Cargo.toml, src-tauri/src/image_io.rs, src-tauri/src/pdf_writer.rs,
     src-tauri/src/ttf_glyphless.rs, src-tauri/src/naming.rs, src-tauri/src/ocr/mod.rs,
     src-tauri/src/ocr/tesseract.rs
5. Native Android JNI & build/packaging scripts:
   - android/rust-jni/Cargo.toml, android/rust-jni/src/lib.rs
   - android/ocr-jni/pandashot_ocr_jni.cpp
   - scripts/build-rust-android.sh, scripts/build-tesseract-android.sh,
     scripts/make-android-keystore.sh, scripts/build-android.sh, scripts/package-android.sh
6. Android Gradle config, manifest, and branding:
   - android/branding.properties, android/settings.gradle.kts, android/build.gradle.kts,
     android/gradle.properties, android/app/build.gradle.kts, android/app/proguard-rules.pro
   - android/app/src/main/AndroidManifest.xml, android/app/src/debug/AndroidManifest.xml,
     android/app/src/main/res/xml/file_paths.xml
   - android/app/src/main/res/values/strings.xml, values-tr/strings.xml, values-fr/strings.xml
7. Android Kotlin implementation & unit tests:
   - android/app/src/main/java/org/pandashot/android/MainActivity.kt
   - android/app/src/main/java/org/pandashot/android/core/NativeCore.kt, ImageMetadata.kt,
     NamingHelper.kt, MediaStoreSaver.kt, ShotProcessor.kt, CropMath.kt, DeletePolicy.kt,
     AppSettings.kt, UnsavedRecovery.kt, ShotRepository.kt
   - android/app/src/main/java/org/pandashot/android/ocr/NativeOcr.kt, OcrService.kt, OcrClient.kt
   - android/app/src/main/java/org/pandashot/android/tile/QuickShotTileService.kt
   - android/app/src/main/java/org/pandashot/android/ui/CropOverlayScreen.kt,
     ShotPreviewScreen.kt, SettingsScreen.kt
   - android/app/src/debug/java/org/pandashot/android/DebugTestActivity.kt
   - android/app/src/test/java/org/pandashot/android/CropMathTest.kt, DeletePolicyTest.kt
8. Automated checks, docs & hygiene:
   - checks/run-android.sh, checks/android_t00_trial.py .. checks/android_t08_release.py
   - README.md, THIRD_PARTY.md, .gitignore
9. Read-only git checks:
   - `git status`, `git diff main -- index.html`, `git diff main --stat`
   - Check whether `spike/android-trial/` or `.idea/` should be excluded or removed before commit.

RED LINES
- Read only. Do NOT edit, install, build, commit, push, or delete anything.
- Do NOT open, read, describe, or upload any private sample files (e.g. `PandaShot_private_samples/`
  or `samples-private/` if present).
- Do not include personal details, keystore passwords, or machine credentials in your report.
- Verify Android / NDK / MediaStore / SAF / Compose / Tesseract API claims against public
  documentation when unsure, and cite the source; send no project code to external websites.

OWNER DECISIONS (do not reopen unless a technical defect makes one impossible)
- No floating Shot Button on Android; integrate directly with Android's built-in screenshot
  features (`Share -> PandaShot`, System Photo Picker, Quick Settings tile, in-app Area Shot crop).
- Zero `MediaProjection`, zero `SYSTEM_ALERT_WINDOW`, zero `AccessibilityService`, zero `INTERNET`
  permission, zero mandatory runtime permissions, zero Google Play Services / proprietary blobs.
- Target OS: Android 10+ (`minSdk 29`, `targetSdk 35`), `arm64-v8a` + `armeabi-v7a` with 16 KB ELF
  page alignment (`p_align >= 16384`).
- Delivery: free direct-download signed APK (`dist-release/PandaShot-Android.apk`) for GitHub
  Releases / `pandashot.app` (F-Droid compatible), plus Play-ready signed bundle
  (`dist-release/PandaShot-Android.aab`) kept ready in case the owner pays the $25 Play fee later.
- Default save folder: `Documents/PandaShot` via `MediaStore`; optional custom folder via SAF
  with internal `filesDir/unsaved/` recovery if revoked or unavailable.
- App languages: English, Turkish, and French (live switching + matching Tesseract `-l` priority:
  `eng+tur+fra` for EN, `tur+eng+fra` for TR, `fra+eng+tur` for FR).
- Testing scope: automated checks on Android 15 emulator + manual testing on the owner's extra
  Android phone (and optionally main phone). Android tablets and Huawei tablets (HarmonyOS / EMUI)
  are out of scope and explicitly marked `NOT TESTED`.
- `main` and `index.html` must remain untouched until after real-phone manual testing.

FACTS OBSERVED ON THE BUILD MAC (2026-12-31)
- Host: macOS 13.5.2 on Apple Silicon (`arm64`), Temurin JDK 17 (`17.0.21.1+2`), Android SDK
  (`platform-tools` adb 37.0.3, `build-tools/35.0.0`, `platforms/android-35`, `ndk/27.2.12479018`),
  Gradle 8.11.1 / AGP 8.7.3 / Kotlin 2.0.21 / Compose BOM `2024.12.01`, AVD `pandashot_api35`
  (`1080x2400`, `420 dpi`, `arm64-v8a`, API 35).
- Automated checks run and observed passing on this Mac:
  - `crates/pandashot-core`: `cargo test` 5/5 passed (including `/Im0` round-trip extraction and
    14,400 pt scrolling clamp).
  - Desktop `src-tauri/`: `cargo test` 36/36 passed after `crates/pandashot-core` extraction.
  - Kotlin unit tests: `CropMathTest` + `DeletePolicyTest` passed via `testDebugUnitTest`.
  - `checks/run-android.sh AT00` .. `AT08`: all 10 suites passed (`AT00`, `AT01`, `AT02`, `AT03a`,
    `AT03b`, `AT04`, `AT05`, `AT06`, `AT07`, `AT08`), including:
    - EN/TR/FR OCR 99.19%–100.00%, 1080×5000 scrolling 94.44% in 762 ms, asymmetric box centers
      96.55% (28/29 within 20 px), 20.20s `:ocr` hard process kill.
    - Stage-2 searchable PDF `max_box_err=0.1850pt`, `3 Tr`, 0 pixel & render diffs, Display P3 ICC
      536 B preserved byte-for-byte, delete-during-OCR non-resurrection guard.
    - Release Airplane-Mode end-to-end tests on both 1080×2400 Display P3 EN+TR dark and 1080×5000
      scrolling screenshots, plus DEX/ELF/manifest/license/cleanliness audits.
- Built release artifacts verified by `AT08`:
  - `dist-release/PandaShot-Android.apk`: `57,224,300` bytes (55 MiB),
    SHA-256 `94d1aa7382190c52be9090a027fa3c016a457f02eb0a75a6208c518838bfb96f`
  - `dist-release/PandaShot-Android.aab`: `20,853,318` bytes (20 MiB),
    SHA-256 `8574e24cedca88a64b052cf5b8964da81de761a4c4b73179581fab4cabaaa4da`
  - Signing keystore lives outside git at
    `~/Library/Application Support/org.pandashot.android/release.keystore`.
- NOT TESTED on real hardware:
  - Real physical Android phone (Samsung / Pixel / Xiaomi OEM screenshot Share sheets, scrolling
    screenshots, real Photo Picker, real Quick Settings tile, real Trash dialog — pending
    `docs/plan/android-owner-checklist.md`).
  - Real Android 10 (API 29) runtime (only unit-tested for `DeletePolicy`; `MediaStore`,
    `PhotoPicker` fallback on API 29, and `AppCompatDelegate.setApplicationLocales` on API 29 have
    not run on an API 29 device).
  - `armeabi-v7a` 32-bit runtime execution (compiled, 16 KB aligned, and audited with `llvm-readelf`,
    but executed only on `arm64-v8a` emulator).
  - Android tablets and Huawei tablets (HarmonyOS / EMUI) — explicitly out of scope (`NOT TESTED`).
  - Real Windows compilation of `src-tauri/` after the `crates/pandashot-core` extraction.

QUESTIONS YOU MUST ANSWER
1. Pixel exactness, ICC & scale (`ImageMetadata.kt`, `crates/pandashot-core/src/image_io.rs`,
   `pdf_writer.rs`, `MainActivity.kt`): does PNG raw-byte bypass + JPEG/WebP EXIF/ICC decoding +
   `resources.displayMetrics.density` scaling + 14,400 pt scrolling clamp truly guarantee 0-diff
   lossless PDFs with preserved Display P3 ICC, no alpha premultiplication, and readable point
   dimensions across Android OEM screenshots (including Display P3, sRGB, CMYK/animated/corrupt
   inputs, and ultra-tall scrolling screenshots)?
2. Shared Rust core & desktop non-regression (`crates/pandashot-core/`, `src-tauri/src/*`): audit
   every file refactored in `src-tauri/`. Could any Windows-only `#[cfg(target_os = "windows")]`
   callsite, `Cargo.toml` path, `export_image.rs`, or macOS build break after extracting
   `crates/pandashot-core`?
3. Isolated `:ocr` service & two-stage concurrency (`OcrService.kt`, `OcrClient.kt`,
   `pandashot_ocr_jni.cpp`, `ShotProcessor.kt`, `MediaStoreSaver.kt`): audit Binder IPC, temp file
   cleanup in `cacheDir`, 20-second `Process.killProcess` timeout, concurrent back-to-back shares,
   delete/rename-during-OCR race conditions (TOCTOU between `ActiveShotRegistry`, `MediaStore`
   `"wt"` overwrite, and SAF `DocumentFile`), and memory peaks on large scrolling screenshots.
4. Android 10 (API 29) through Android 15 (API 35) compatibility (`MainActivity.kt`,
   `MediaStoreSaver.kt`, `ShotRepository.kt`, `DeletePolicy.kt`, `QuickShotTileService.kt`): check
   API-level guards on `PickVisualMedia`, `MediaStore.createTrashRequest`, `IS_PENDING`,
   `startActivityAndCollapse(PendingIntent)` vs deprecated overload on API 34+,
   `AppCompatDelegate.setApplicationLocales` (does `AppLocalesMetadataHolderService` or
   `AppCompatActivity` requirement hold when using `ComponentActivity`?!), and `FileProvider` URIs.
5. Area Shot crop & touch math (`CropMath.kt`, `CropOverlayScreen.kt`, `ShotPreviewScreen.kt`):
   audit coordinate mapping between scaled Compose `Canvas`/`Image` (`ContentScale.Fit` letterboxing
   and aspect ratio) and source image pixels, all four drag directions, minimum size guard, high-DPI
   touch hit targets, and memory usage when decoding full-resolution screenshots for preview/crop.
6. Storage, SAF custom folder & `unsaved/` recovery (`MediaStoreSaver.kt`, `UnsavedRecovery.kt`,
   `AppSettings.kt`, `NamingHelper.kt`): audit MediaStore collision suffixes, SAF
   `takePersistableUriPermission` lifecycle, revoked-tree detection, `unsaved/` recovery atomicity
   (no overwrite, partial-write cleanup, Stage-2 OCR upgrade targeting `unsaved/`), and corrupted
   `settings.json` recovery.
7. EN/TR/FR localization, OCR language order & 360 dp UI (`values*/strings.xml`, `OcrClient.kt`,
   `SettingsScreen.kt`, `ShotPreviewScreen.kt`, `MainActivity.kt`): check for untranslated or
   hardcoded English strings, awkward Turkish/French phrasing, whether `setApplicationLocales`
   actually works cleanly in release builds (check ProGuard/R8 & Activity base class!), and whether
   any label/button clips on 360 dp phones.
8. Release security, manifest, ProGuard/R8 & JNI safety (`android/app/build.gradle.kts`,
   `proguard-rules.pro`, `AndroidManifest.xml`, `android/app/src/debug/`, `rust-jni/src/lib.rs`,
   `pandashot_ocr_jni.cpp`): verify `DebugTestActivity` is impossible in release, zero forbidden
   permissions, zero Play Services/HTTP libs, safe JNI exception/UTF-8/buffer handling (no leaks or
   UB on invalid inputs), and R8 keep rules for JNI native methods & Kotlin classes.
9. Native builds, 16 KB alignment & supply-chain/licensing (`scripts/build-tesseract-android.sh`,
   `scripts/build-rust-android.sh`, `THIRD_PARTY.md`, `android/app/build.gradle.kts`): verify all
   pinned SHA-256 hashes, `CpuFeaturesNdkCompat` NDK shim safety, GPL-3.0 compatibility of every
   bundled library/font/tessdata/AndroidX dependency, and reproducible APK/AAB asset bundling of
   `LICENSE` and `THIRD_PARTY.md`.
10. Weak checks / false-green audit (`checks/android_t00_trial.py` .. `checks/android_t08_release.py`):
    for `AT00` through `AT08`, name concrete ways a check could pass while the real app is broken
    (e.g., `DebugTestActivity` bypassing real Compose UI gestures, missing `AT08` sub-checks,
    or mocked vs real MediaStore/SAF paths), or state none found.
11. Repo hygiene & branch cleanliness (`git status`, `.gitignore`, `spike/android-trial/`, `.idea/`):
    identify any temporary trial artifacts, large tracked binaries, IDE files, or keystore/PDF risks
    that must be cleaned or gitignored before committing on `android-milestone`.
12. Release readiness before owner phone testing & merge: list exact blockers (if any) before the
    owner runs `docs/plan/android-owner-checklist.md` on their extra Android phone, commits, and
    eventually adds `PandaShot-Android.apk` to GitHub Releases and `index.html`.

REPORT FORMAT
Use a Short Numbered Checklist with an overall verdict of **GREEN**, **AMBER**, or **RED**:
- **GREEN:** Ready for owner manual testing (`docs/plan/android-owner-checklist.md`) and commit.
- **AMBER:** Core architecture is solid; fix the listed P0/P1 items first, then proceed.
- **RED:** A core correctness, security, licensing, or desktop-breakage defect requires rework.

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

- **GREEN:** Run `docs/plan/android-owner-checklist.md` by hand on your extra Android phone, then
  decide when to commit, push, and publish `dist-release/PandaShot-Android.apk` alongside the Mac
  and Windows releases.
- **AMBER:** Review the P0/P1 findings, hand the Fix Handoff Prompt back to Antigravity, re-run the
  affected `checks/run-android.sh` tickets, and re-package.
- **RED:** Re-open planning before testing on your phone or releasing.
