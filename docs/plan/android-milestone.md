# Android milestone: plan

Status: built and emulator-verified across Android 10 (API 29), Android 11 (API 30), and Android 15 (API 35) on branch android-milestone (not merged to main); pending owner real-phone checklist (docs/plan/android-owner-checklist.md) and release approval.
Terms are defined in `GLOSSARY.md`.

## Goal of this milestone

An Android 10 (API 29) and newer (`targetSdk 35`) phone app with core parity to macOS and Windows
PandaShot: Screen Shot (via Android's built-in screenshot Share sheet, in-app Photo Picker, and
Quick Settings tile — supporting both normal and long scrolling screenshots), Area Shot (exact
whole-pixel crop), exact lossless searchable PDFs (English, Turkish, and French on-device OCR with
zero network access), full English/Turkish/French app language support, Post-Shot preview (Open,
Share, Area Shot, Save As in PDF/PNG/JPEG, Rename, Delete), Recent Shots library, Settings and
`unsaved/` recovery, signed direct-download APK (`PandaShot-Android.apk`), and a Play-ready bundle
(`PandaShot-Android.aab`).

## Owner decisions (2026-12-31)

1. **No floating Shot Button; integrate with Android's built-in screenshot features:** On small
   phone screens a floating button gets in the way, and Android 14+ shows a screen-recording
   warning dialog on every `MediaProjection` capture. Instead, PandaShot integrates with Android's
   native screenshot flow: users take a normal (or scrolling) Android screenshot and tap
   **Share → PandaShot**, or pick a screenshot from inside PandaShot or via a Quick Settings tile.
   Zero `MediaProjection`, `SYSTEM_ALERT_WINDOW`, or `AccessibilityService`.
2. **Delivery format:** Start with a free direct-download signed APK
   (`dist-release/PandaShot-Android.apk`, published on GitHub Releases and `https://pandashot.app`,
   with zero Google Play Services or proprietary blobs so it is also F-Droid compatible), while
   keeping Google Play readiness (`org.pandashot.android`, 16 KB ELF page alignment, signed `.aab`,
   zero restricted permissions) for later if the owner chooses to pay the one-time $25 Play Console
   fee and complete the 12-tester / 14-day closed testing requirement.
3. **Test devices:** Run all automated checks on an `arm64-v8a` Android Emulator on this Mac, and
   run final hand checks on the owner's **extra Android phone** (and optionally their main Android
   phone). Android tablets and Huawei tablets (HarmonyOS / EMUI) are out of scope for real-hardware
   testing in this milestone and must be honestly marked `NOT TESTED` (zero Google Play Services
   makes APK installation possible on APK-compatible Huawei devices, but unverified).
4. **Supported Android versions:** Android 10 (API 29) and newer (`minSdk 29`, `targetSdk 35`),
   with a phone-first responsive Jetpack Compose layout.
5. **Languages:** English, Turkish, and French app menus and on-device text recognition
   (`eng+tur+fra` for EN/TR; `fra+eng+tur` for FR), matching Mac and Windows and ready for Step 11
   (Spanish, Hindi, Chinese).
6. **Privacy and zero mandatory permissions:** `android.permission.INTERNET` is NOT declared in the
   merged manifest; zero network clients, analytics, or Google Play Services; `MediaStore` writes
   to `Documents/PandaShot` and Android's system Photo Picker reads user-selected screenshots with
   zero runtime permissions.
7. **Website and desktop safety:** Keep `index.html` untouched until after a real phone install
   check passes. Never break Mac or Windows `src-tauri/` builds (`cargo test` in `src-tauri/` must
   stay green whenever shared Rust code is touched).
8. **Git and secrets rules:** Work on branch `android-milestone` (branched from `main`), commit
   email `31666573+orcunkoraliseri@users.noreply.github.com`, never commit or push without owner
   approval. Keep private samples and release signing keystores strictly outside git.

## Out of scope

Floating Shot Button, live `MediaProjection` screen capture, `AccessibilityService`, Chrome
Document Shot extension (Android Chrome does not support desktop native messaging extensions),
Google Play publishing and fees, iPadOS, Huawei tablet / Android tablet hardware verification,
Spanish/Hindi/Chinese (Step 11), AI summary (Step 12), editing/blurring/merging, any network
access or update check, and any live website edits until post-audit owner sign-off.

## Facts about this Mac (2026-12-31)

- macOS 13.5.2, Apple Silicon (`arm64`), ~252 GB free disk space.
- Installed: Rust (`aarch64-apple-darwin`, `x86_64-apple-darwin`, Windows targets), Node, `cmake`,
  `ninja`, `uv`, Homebrew (`/opt/homebrew/bin/brew`), Java 8 only (`1.8.0_513`), Antigravity
  `Android CLI` plugin (`android-cli`, `android-device-hub`, `compose-preview`).
- Not yet installed (allowed to install in `AT00`): `android` CLI binary (`darwin_arm64`), ARM64
  JDK 17 (binary distribution — avoid Homebrew source compilations on macOS 13), Android SDK
  packages (`platform-tools`, `build-tools;35.0.0`, `platforms;android-35`, `ndk;27.2.12479018`,
  `emulator`, `system-images;android-35;default;arm64-v8a`), Rust Android targets
  (`aarch64-linux-android`, `armv7-linux-androideabi`).
- Python independent PDF/image check tools run through `uv` with source builds off:
  `uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow`.

## Rules for whoever builds it

- Private sample files stay out of git, test fixtures, and reports. Use invented content only.
- Do not commit, push, publish, send, or delete anything without the owner's approval.
- Installing the tools named in a ticket is allowed. Anything else needs the owner's approval.
- Never weaken a check to make it pass. If a ticket fails the same check three times after real fix
  attempts, stop and report.
- Steps marked OWNER need a person. Collect them in `docs/plan/android-owner-checklist.md` in plain
  words, set such tickets to `automated checks passed, owner test pending`, and never mark an OWNER
  step as passed yourself.
- Update each ticket's Status: `ready`, `in progress`, `waiting for owner`,
  `automated checks passed`, `owner test pending`, `done`, or `blocked`.
- Besides its own Files, every ticket may update this plan (status lines only),
  `docs/plan/android-owner-checklist.md`, `checks/run-android.sh`, and `.gitignore`.

## Technical choices all tickets share

- **Native Android app (`android/`):** Kotlin + Jetpack Compose + Material 3
  (`org.pandashot.android`, `minSdk 29`, `targetSdk 35`, GPL-3.0, zero Google Play Services).
  Product name and application identifier are configured in one documented place
  (`android/app/build.gradle.kts` and `strings.xml`).
- **Shared pure-Rust core (`crates/pandashot-core/` + `android/rust-jni/`):** Extract
  `pdf_writer.rs`, `ttf_glyphless.rs`, `image_io.rs`, `naming.rs` (pure-Rust sanitize and
  date-format helpers), and `ocr::OcrWord` types into `crates/pandashot-core/`, shared by both
  `src-tauri/` and `android/rust-jni/` (`libpandashot_core.so`, compiled for `arm64-v8a` and
  `armeabi-v7a` with `-Wl,-z,max-page-size=16384`). Do NOT touch `src-tauri/` during `AT00`;
  extract in `AT01` and prove desktop `cargo test` passes 100%.
- **Exact pixel and ICC pipeline:**
  - **PNG inputs (primary Android screenshot path):** Pass raw PNG bytes directly into Rust
    `decode_png_exact` (NEVER route through Android `BitmapFactory`, which can premultiply alpha,
    apply color-space transforms, or strip raw `iCCP` bytes). Guarantees 0 pixel differences and
    byte-identical ICC profile embedding. Fully opaque RGBA drops alpha; real transparency is
    refused with a clear message.
  - **JPEG / WebP inputs (OEM JPEG screenshots or shared photos):** Decode without scaling
    (`inScaled = false`), apply EXIF orientation, extract ICC profile if present, and embed
    lossless 8-bit RGB into the PDF (no second lossy re-encoding).
  - **PDF page size in points:** Derive `scale` from device logical density
    (`resources.displayMetrics.density`, clamped to `[1.0, 4.0]`, matching macOS Retina 2× and
    Windows 1.5× logical scaling — or PNG `pHYs` DPI when present) so the single-page PDF preserves
    exact 1:1 aspect ratio and readable point dimensions with zero margins, headers, footers, or
    forced A4; clamp `scale` only if an ultra-long scrolling screenshot would exceed PDF 1.7's
    14,400 pt MediaBox limit (keeping 100% full-resolution pixels).
- **Bundled Tesseract 5.5.0 in isolated `:ocr` service process:**
  - `scripts/build-tesseract-android.sh` compiles the exact same pinned sources and SHA-256
    checksums as macOS and Windows via Android NDK (`ndk;27.2.12479018`) for `arm64-v8a` and
    `armeabi-v7a`, linked with `-Wl,-z,max-page-size=16384`:
    - `zlib 1.3.1`: `9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23`
    - `libpng 1.6.44`: `0ef5b633d0c65f780c4fced27ff832998e71478c13b45dfb6e94f23a82f64f7c`
    - `leptonica 1.85.0`: `3745ae3bf271a6801a2292eead83ac926e3a9bc1bf622e9cd4dd0f3786e17205`
    - `tesseract 5.5.0`: `f2fb34ca035b6d087a42875a35a7a5c4155fa9979c6132365b1e5a28ebc3fc11`
    - `tessdata_fast 4.1.0`:
      - `eng.traineddata`: `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`
      - `tur.traineddata`: `7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7`
      - `fra.traineddata`: `ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca`
  - Statically link `zlib`, `libpng`, `leptonica`, and `tesseract` into `libpandashot_ocr.so`
    loaded inside an isolated Android Service (`android:process=":ocr"`). This complies with
    Android 10+ W^X restrictions (no `exec()` from `filesDir`) and enables true 20-second hard
    termination via `Process.killProcess()` without crashing the main app or leaking threads.
  - Apply the same dark-background luminance check and pixel inversion plus language-prioritized
    `-l` ordering (`eng+tur+fra` for EN, `tur+eng+fra` for TR, `fra+eng+tur` for FR). If `AT00`
    shows single-pass LSTM slows down or drops accuracy on tall scrolling screenshots (>3000 px
    tall), tile OCR vertically with word Y-offset stitching in `AT03a`.
- **Storage, two-stage save, and safe delete:**
  - Default folder: `Documents/PandaShot` via `MediaStore` (`IS_PENDING = 1` until complete, zero
    runtime storage permissions on Android 10+). Custom folder via Storage Access Framework
    (`ACTION_OPEN_DOCUMENT_TREE`), with automatic fallback to internal `filesDir/unsaved/` recovery
    if the chosen folder becomes unavailable or revoked.
  - Two-stage save matching Mac and Windows: write the exact image-only PDF immediately
    (`write_image_pdf_fast`) so the preview opens fast, then upgrade atomically once `:ocr`
    finishes; never resurrect a deleted or moved PDF.
  - Delete uses `MediaStore.createTrashRequest()` on Android 11+ (API 30+); on Android 10 (API 29),
    shows an explicit permanent-delete confirmation dialog.
- **Signing:** Local release keystore stored outside git (e.g.
  `~/Library/Application Support/org.pandashot.android/release.keystore`), backed up by the owner,
  with `.keystore`, `.jks`, and `keystore.properties` gitignored.
- **Independent verification (`checks/run-android.sh` + `checks/android_*.py`):** Uses the same
  `uv` + `pikepdf==8.15.1` + `pypdfium2==5.16.1` + `pillow` tools on PDFs pulled from the emulator
  via `adb pull`, plus `android` CLI (`android layout`, `android screen`), `aapt2`/`apkanalyzer`,
  and NDK `llvm-readelf`. Every check proves the tested subject is present and includes negative
  self-tests that fail on deliberately wrong inputs.

---

# Tickets

Order: AT00, AT01, AT02, AT03a, AT03b, AT04, AT05, AT06, AT07, AT08.

### AT00: Trial of the risky Android parts
Status: done
Blocked by: none
Delivers: Small throwaway programs in `spike/android-trial/` (zero changes to `src-tauri/`) and
`scripts/build-tesseract-android.sh` that prove:
(a) Tooling setup on macOS 13.5.2 arm64: `android` CLI (`darwin_arm64`), ARM64 JDK 17 (binary
    distribution, no Homebrew source builds), Android SDK (`platform-tools`, `build-tools;35.0.0`,
    `platforms;android-35`, `ndk;27.2.12479018`, `emulator`,
    `system-images;android-35;default;arm64-v8a`), and Rust targets (`aarch64-linux-android`,
    `armv7-linux-androideabi`) install cleanly, build a minimal Kotlin + Jetpack Compose APK, and
    boot an `arm64-v8a` Android 15 emulator.
(b) Rust JNI library (`libpandashot_core.so`, 16 KB ELF page-aligned) builds via NDK and writes an
    exact lossless PDF from a PNG on Android with 0 pixel differences and byte-identical ICC
    profile.
(c) Pinned NDK build of `zlib 1.3.1`, `libpng 1.6.44`, `leptonica 1.85.0`, and `tesseract 5.5.0`
    (all downloads verified against pinned SHA-256 checksums) runs inside an isolated
    `android:process=":ocr"` service, achieves >= 95% word accuracy on invented 1080 x 2400 EN/TR/FR
    dark-on-light and light-on-dark phone screens plus a 1080 x 5000 scrolling screenshot, records
    timings, and cleanly hard-kills a forced 20-second hang without crashing the UI process.
(d) `ACTION_SEND` screenshot share intent and `MediaStore` write to `Documents/PandaShot` work on
    the emulator with zero runtime permissions.
All measurements, timings, scrolling-OCR findings, and any failures are recorded in
`docs/plan/android-t00-results.md`. If (a), (b), (c), or (d) fails, stop and report options.
Files: `spike/android-trial/`, `scripts/build-tesseract-android.sh`,
`docs/plan/android-t00-results.md`, `checks/android_t00*`, `checks/run-android.sh`
Verify: `checks/run-android.sh AT00` passes:
- `arm64-v8a` Android 15 emulator boots and installs/runs the trial APK.
- Pulled PDF passes `pikepdf` raw `/Im0` 0-diff pixel check, Flate filter, and byte-identical ICC.
- `llvm-readelf -l` confirms `p_align >= 16384` (16 KB alignment) on every built `.so`.
- OCR accuracy >= 95% on EN/TR/FR dark and light 1080 x 2400 screens; 1080 x 5000 scrolling timing
  and accuracy recorded in `docs/plan/android-t00-results.md`.
- Forced 20-second hang kills `:ocr` cleanly while main process stays alive.
- `ACTION_SEND` saves to `Documents/PandaShot` with zero runtime permissions requested or granted.
- `src-tauri/` is completely untouched.

### AT01: Android app shell & shared Rust core
Status: done
Blocked by: AT00
Delivers: The real `android/` Gradle + Kotlin + Jetpack Compose project (`org.pandashot.android`,
`minSdk 29`, `targetSdk 35`, GPL-3.0, PandaShot adaptive launcher icon generated from `icon.svg` /
`icon-source.png`, zero `INTERNET` permission, single-place branding, `.gitignore` rules for
`.keystore`, `.jks`, and `keystore.properties`). Extracts pure-Rust `crates/pandashot-core/`
(`pdf_writer`, `ttf_glyphless`, `image_io`, pure-Rust `naming` helpers, `ocr::OcrWord`) shared by
both `src-tauri/` and `android/rust-jni/`.
Files: `crates/pandashot-core/`, `src-tauri/`, `android/`, `checks/android_t01_app.py`,
`.gitignore`
Verify: `checks/run-android.sh AT01` and all of these pass:
- Desktop `cargo test` inside `src-tauri/` passes 100% with 0 failures and 0 new warnings.
- Android debug APK builds for `arm64-v8a`, installs on the emulator, launches cleanly, stays alive
  after 5 seconds, and renders the empty home screen (`android layout` confirms PandaShot UI).
- `aapt2 dump permissions` confirms `android.permission.INTERNET` is absent from the merged
  manifest and `minSdkVersion == 29`, `targetSdkVersion == 35`.
- A temporary copy with a changed product name and application ID builds an APK carrying the new
  values.

### AT02: Exact PDF from screenshot & safe naming on Android
Status: done
Blocked by: AT01
Delivers: Connects `android/rust-jni/` (`libpandashot_core.so`) to Kotlin `PdfBuilder`: raw-PNG
bypass directly into `decode_png_exact` (0 pixel diffs + exact ICC bytes; opaque RGBA drops alpha;
real transparency refused with clear message), lossless JPEG/WebP decode (`inScaled = false`, EXIF
orientation respected, ICC extracted if present), page size derived from `densityDpi / 72.0` (or
PNG `pHYs`) with 14,400 pt MediaBox clamp for extreme scrolling screenshots, PandaShot safe naming
(`naming.rs`), and atomic `MediaStore` write (`IS_PENDING = 1` -> `0`) to `Documents/PandaShot`
that never overwrites.
Files: `crates/pandashot-core/`, `android/`, `checks/android_t02_pdf.py`, `checks/fixtures/`
Verify: `checks/run-android.sh AT02` and all of these pass:
- Fixtures cover 1080 x 2400 phone PNG, odd size (1001 x 777), 1080 x 5000 scrolling PNG, Display
  P3 ICC profile, opaque RGBA, real transparency (refused cleanly), and JPEG screenshot with EXIF
  orientation.
- Pulled PDFs pass `pikepdf` checks: raw `/Im0` RGB stream equals source pixels with 0 differences
  (for all PNG fixtures), `/FlateDecode` filter, linked `/ICCBased` stream bytes equal source ICC,
  no `/Decode` entry, 1 page, exact placement matrix, dimensions within 0.01 pt, valid syntax, and
  ultra-tall scrolling clamp <= 14,400 pt.
- Naming table covers `/`, `:`, Turkish letters in both Unicode forms, leading dots, empty title,
  300 letters, 300 emoji, and duplicate names (existing file hash unchanged).
- Negative self-tests confirm the check fails on 1 changed pixel, JPEG stream, unlinked ICC, and
  shifted placement.

### AT03a: Bundled Tesseract OCR in isolated `:ocr` service
Status: done
Blocked by: AT02
Delivers: Integrates `scripts/build-tesseract-android.sh` (`arm64-v8a` and `armeabi-v7a`, 16 KB
page-aligned, SHA-256 verified) and `eng`/`tur`/`fra` `tessdata_fast` into `android/` assets and
`jniLibs`. Runs OCR inside `android:process=":ocr"` with dark-background luminance check and
inversion, language-prioritized `-l` ordering (`eng+tur+fra` / `fra+eng+tur`), vertical band tiling
for tall scrolling screenshots if indicated by `AT00`, and a 20-second hard PID kill. Updates
`THIRD_PARTY.md` with Android native/Kotlin components and GPL-3.0-compatible licenses.
Files: `scripts/build-tesseract-android.sh`, `android/`, `checks/android_t03a_ocr.py`,
`THIRD_PARTY.md`
Verify: `checks/run-android.sh AT03a` and all of these pass:
- Freshly generated 1080 x 2400 phone screens (dark on light and light on dark) achieve >= 95% word
  accuracy in English, Turkish, and French (NFC, case-sensitive alphanumeric comparison).
- Turkish fixture returns all of `ç ğ ı İ ö ş ü`; French fixture returns accented letters
  (`é è ê ë à â ç î ï ô ù û œ`).
- At least 95% of recognized words have box centers within half a line height on an asymmetric
  layout.
- 1080 x 5000 scrolling benchmark time and accuracy are printed and verified.
- Forced hang is hard-killed at 20 seconds, `:ocr` PID disappears, and the main app stays responsive.
- `llvm-readelf` confirms both `arm64-v8a` and `armeabi-v7a` `.so` files are 16 KB page-aligned and
  link only allowed Android NDK system libraries.

### AT03b: Searchable PDF & fast two-stage save
Status: done
Blocked by: AT03a
Delivers: Two-stage save pipeline matching macOS and Windows: writes the exact lossless image-only
PDF immediately (`write_image_pdf_fast`) so preview opens fast, then runs `:ocr` in the background
and atomically replaces the PDF with the searchable version (invisible `3 Tr` text with embedded
glyphless TrueType font). Follows a moved/renamed PDF, never resurrects a deleted PDF, and keeps
the valid image-only PDF with a clear notice if tessdata is missing or OCR times out.
Files: `android/`, `checks/android_t03b_searchable_pdf.py`
Verify: `checks/run-android.sh AT03b` and all of these pass:
- `pypdfium2` extracts every OCR word including all Turkish and French accented letters.
- Word bounding boxes match OCR boxes within 1 pt (target 0.000 pt) across multiple lines.
- Content stream uses invisible rendering mode (`3 Tr`), not white or transparent ink.
- Rendering with and without the text layer produces 0 pixel differences; `AT02` checks still pass.
- Simulated missing tessdata, forced 20-second timeout, and deleting the PDF before OCR finishes
  all behave safely (valid PDF kept on OCR failure; deleted PDF never restored).

### AT04: Share-to-PandaShot, Photo Picker & Quick Settings tile (Screen Shot end to end)
Status: automated checks passed, owner test pending
Blocked by: AT03b
Delivers: Registers `ACTION_SEND` (`image/*`) intent filter so PandaShot appears in Android's
screenshot preview Share sheet and Gallery Share menu, adds an in-app **New Shot** Photo Picker
(`PickVisualMedia`), and adds a zero-permission Quick Settings `TileService` ("PandaShot") that
opens the picker. Handles both normal and long scrolling screenshots end to end and rejects
corrupted or non-image intents cleanly.
Files: `android/`, `checks/android_t04_share_shot.py`
Verify: `checks/run-android.sh AT04` and all of these pass:
- Pushing invented normal (1080 x 2400) and scrolling (1080 x 5000) PNG screenshots to the emulator
  and dispatching `ACTION_SEND` saves exact searchable PDFs in `Documents/PandaShot` with 0 pixel
  diffs, exact ICC, and searchable EN/TR/FR text.
- Corrupted or non-image `ACTION_SEND` inputs show a clear error and save no file.
- Quick Settings tile component is declared and launchable with zero runtime permissions.
OWNER: Take a normal screenshot and a scrolling screenshot on your extra Android phone, tap
**Share → PandaShot**, and confirm both save cleanly and open as searchable PDFs.

### AT05: Area Shot (exact whole-pixel crop)
Status: automated checks passed, owner test pending
Blocked by: AT04
Delivers: Touch crop overlay (accessible from Post-Shot preview or via optional "Crop before saving"
setting) with corner/edge drag handles, whole-pixel snapping, image-boundary clamping, and cancel.
Crops using Rust `crop_rgb_exact` (zero resampling, exact ICC preserved) and saves a new searchable
Area Shot PDF.
Files: `crates/pandashot-core/`, `android/`, `checks/android_t05_areashot.py`
Verify: `checks/run-android.sh AT05` and all of these pass:
- Center, edge, and odd-pixel crops match the exact corresponding sub-rectangle of the source PNG
  with 0 pixel differences, preserved ICC profile, and exact point page size.
- Kotlin and Rust unit tests cover all four drag directions, dragging past image edges (clamped),
  zero-size guard, and cancel (saves nothing).
OWNER: Crop an Area Shot around a crisp border on your extra Android phone and confirm the edges
match with no dimming or blur.

### AT06: Post-Shot Preview, Actions & Recent Shots Library
Status: automated checks passed, owner test pending
Blocked by: AT05
Delivers: Post-Shot preview screen with live OCR progress indicator ("Reading text…" ->
"Searchable · N words") and all actions: **Open** (external PDF viewer via `MediaStore` /
`FileProvider` URI), **Share** (shares the `.pdf` file), **Area Shot** (crop), **Save As** (PDF,
exact lossless PNG extracted from `/Im0`, or JPEG via `ACTION_CREATE_DOCUMENT`, remembering the last
chosen format), **Rename** (applies PandaShot naming rules, keeps `.pdf`, never overwrites), and
**Delete** (`MediaStore.createTrashRequest()` on Android 11+; explicit permanent-delete dialog on
Android 10). Home screen lists **Recent Shots** from `Documents/PandaShot` for reopening, sharing,
renaming, or deleting.
Files: `android/`, `checks/android_t06_preview_actions.py`
Verify: `checks/run-android.sh AT06` and all of these pass:
- Rename enforces naming rules, keeps `.pdf`, and refuses to overwrite an existing file.
- Save As produces valid PDF, exact lossless PNG (0 pixel diffs against `/Im0`), and JPEG copies,
  and remembers the last format across restarts.
- Share intent carries the exact `.pdf` URI with read permission grant.
- Delete moves the PDF to Trash on Android 11+ (verified on Android 15 emulator) and shows an
  explicit confirmation path on API 29 unit tests.
- Recent Shots list reflects saved, renamed, and deleted PDFs accurately.
OWNER: Try Open, Share, Area Shot, Save As (PDF/PNG/JPEG), Rename, and Delete on your extra Android
phone.

### AT07: Settings, Custom Folder Recovery & Multi-language UI (EN / TR / FR)
Status: automated checks passed, owner test pending
Blocked by: AT06
Delivers: Settings screen with live **English**, **Türkçe**, and **Français** language switching
(AndroidX per-app locale + matching Tesseract `-l` priority), default Share behavior toggle (Save
immediately vs Ask to crop first), custom save folder picker (`ACTION_OPEN_DOCUMENT_TREE`) with
automatic internal `filesDir/unsaved/` recovery when the folder is revoked or unwritable (persists
across restarts until moved or deleted), and About / Open-source Licenses (`LICENSE` +
`THIRD_PARTY.md`) / Donate (external browser link only, zero in-app network calls). Complete string
resources in `values/`, `values-tr/`, and `values-fr/`.
Files: `android/`, `checks/android_t07_settings_i18n.py`
Verify: `checks/run-android.sh AT07` and all of these pass:
- Switching between EN, TR, and FR updates all visible screens immediately, survives restart, and
  updates OCR language priority.
- Narrow-phone (360 dp) layout inspection via `android layout` confirms no clipped or overlapping
  labels in EN, TR, or FR.
- Revoking or breaking the custom folder writes the complete PDF to `filesDir/unsaved/` with hash
  preserved, offers recovery after restart, and moves it cleanly once a valid folder is picked.
- Damaged preferences fall back cleanly to defaults with a notice.
OWNER: Switch languages between English, Türkçe, and Français on your extra Android phone, take a
dark-background Turkish and French Shot, and search accented words in your PDF viewer.

### AT08: Signed Release APK, Play-Ready Bundle & Full Release Audit
Status: automated checks passed, owner test pending
Built release artifacts (2026-12-31, post-IMP-recheck `AT08` PASS on API 29, API 30, and API 35):
- `dist-release/PandaShot-Android.apk`: `57,331,452` bytes (55 MiB), SHA-256 `198601f25074c57f124698c91ce11e1e47a04228a6def89f664f4983419d33b3`
- `dist-release/PandaShot-Android.aab`: `20,897,513` bytes (20 MiB), SHA-256 `dc3740a3d639af2a2176bc7696da68bbc0247c09629f67819484927a2cf24a59`
Blocked by: AT07
Delivers: `scripts/build-android.sh` and `scripts/package-android.sh` producing a signed release
APK (`dist-release/PandaShot-Android.apk`) and Play-ready AAB (`dist-release/PandaShot-Android.aab`)
using a local keystore outside git (with owner backup instructions). Updates `README.md` (Android
install steps, testing scope noting emulator + extra Android phone and Android/Huawei tablets
`NOT TESTED`) and `THIRD_PARTY.md`. Keeps `index.html` untouched until owner real-phone approval.
Files: `scripts/build-android.sh`, `scripts/package-android.sh`, `android/`,
`checks/android_t08_release.py`, `README.md`, `THIRD_PARTY.md`,
`docs/plan/android-owner-checklist.md`
Verify: `checks/run-android.sh AT08` and all of these pass:
- Release APK and AAB build cleanly and verify signature with `apksigner verify`.
- Merged manifest audit confirms `android.permission.INTERNET`, `SYSTEM_ALERT_WINDOW`,
  `FOREGROUND_SERVICE_MEDIA_PROJECTION`, and `BIND_ACCESSIBILITY_SERVICE` are all ABSENT.
- DEX bytecode audit confirms zero Google Play Services, Firebase, or HTTP client libraries
  (`okhttp`, `retrofit`, `ktor`, `volley`) exist in the APK.
- `llvm-readelf` confirms 16 KB page alignment (`p_align >= 16384`) and clean system-only library
  dependencies for all `arm64-v8a` and `armeabi-v7a` `.so` files.
- `LICENSE` (GPL-3.0) and `THIRD_PARTY.md` are bundled inside APK assets.
- Cleanliness audit confirms no PDFs or private samples are tracked in git or bundled in the APK
  (with a negative self-test that adds an invented PDF to a temporary APK copy and proves the check
  fails).
- Release APK installs on the emulator with **Airplane Mode enabled** and passes the full `AT02` to
  `AT07` automated suite.
- Desktop `cargo test` inside `src-tauri/` still passes 100%.
OWNER: Complete `docs/plan/android-owner-checklist.md` on your extra Android phone (direct APK
install, Airplane Mode offline Shot, normal + scrolling screenshots, Area Shot, actions, EN/TR/FR
search, and backing up the local signing keystore). Android tablets and Huawei tablets: NOT TESTED.

## Post-IMP-fix verification (2026-12-31)

All 12 findings (P0 #1–3, P1 #4–10, P2 #11–12) from `docs/plan/android-imp-result-claude.md` were
reproduced against the unfixed build first (F2 created 5 duplicate PDFs across rotation/theme
changes; F3 Display P3 WebP had `max_channel_diff=60` and CMYK JPEG kept a CMYK ICC profile; F7
system Back exited the app from Settings; F12 left 14 untracked `.idea/` and trial binary files),
fixed, and verified across three Android versions:

- **Android 10 (`API 29`) platform defect found & resolved during API 29 emulator testing:** In AOSP
  Android 10 (`android-10.0.0_r47` `MediaProvider.java`), `MediaStore.Files` rows in `Documents/`
  (`MEDIA_TYPE_NONE`, `IS_DOWNLOAD=0`) reject `DISPLAY_NAME` rename (`updateInternal`, lines
  4646–4654) and skip physical file deletion in `deleteInternal()`. To keep zero storage permissions
  while supporting atomic rename and true physical deletion on Android 10, `MediaStoreSaver` saves
  to `Download/PandaShot` via `MediaStore.Downloads` on API 29 and `Documents/PandaShot` via
  `MediaStore.Files` on API 30–35 (with `SettingsScreen` showing the active default folder).
- **Unit & Rust tests:** `crates/pandashot-core` `cargo test` 5/5 PASS; desktop `src-tauri` `cargo
  test` 36/36 PASS; Kotlin `testDebugUnitTest` (`CropMathTest`, `DeletePolicyTest`,
  `IccValidatorTest`, `ImageMetadataTest`) PASS.
- **Android 15 (`pandashot_api35`, API 35):** `AT01`–`AT08` PASS (`AT00` Android trial checks all
  passed; only its pre-`AT01` `git diff src-tauri/` guard flagged `AT01`'s `crates/pandashot-core`
  extraction). Real Delete button moves owned PDFs to MediaStore Trash (`IS_TRASHED=1`). Visual
  screenshot inspection confirmed dark-mode surfaces and legible light system-bar icons on Home and
  Preview. Final signed release APK/AAB verified in Airplane Mode.
- **Android 11 (`pandashot_api30`, API 30):** `AT01`, `AT02`, `AT03b`, `AT04`, `AT05`, `AT06`
  (real Delete button -> MediaStore Trash `IS_TRASHED=1`), `AT07`, and `AT08` (final signed release
  APK/AAB in Airplane Mode + real Delete -> Trash) ALL PASS.
- **Android 10 (`pandashot_api29`, API 29):** `AT01`, `AT02`, `AT03b` (native MediaStore rename in
  `8 ms`), `AT04`, `AT05`, `AT06` (real Delete button -> explicit `"Delete permanently?"` dialog
  followed by physical file deletion from `/sdcard/Download/PandaShot/`), `AT07` (EN/TR/FR locale
  persistence across restart + 360 dp all 5 screens + dark mode + unsaved recovery), and `AT08`
  (final signed release APK/AAB in Airplane Mode + real Delete confirmation dialog) ALL PASS.
- **NOT TESTED:** Real physical Android phone (OEM screenshot Share sheets, Photo Picker, Quick
  Settings tile — pending `docs/plan/android-owner-checklist.md`), `armeabi-v7a` 32-bit device
  runtime execution (compiled, 16 KB aligned, and audited with `llvm-readelf` only), Android
  tablets, Huawei tablets (HarmonyOS / EMUI), and a real Windows compilation of `src-tauri/`.

## Post-IMP-recheck verification (2026-12-31)

All 10 findings (P1 #1–#3, P2 #4–#10) from `docs/plan/android-imp-recheck-result-claude.md` were
fixed after proving baseline failures for all 3 P1 findings on unmodified `src/main/`, plus two
genuine multi-API bugs discovered and fixed during cross-version emulator testing:

- **Baseline P1 failures proved on unmodified `src/main/`:**
  - **P1 #1a (two-task crop deletion):** Opening a second `MainActivity` task deleted Task 1's active
    `crop_ready_*.png` file.
  - **P1 #1b (slow Stage-2 write + concurrent recovery):** Concurrent `recoverInterruptedUpgrades()`
    ran mid-upgrade and produced an invalid/corrupted PDF (`upgraded=False, concurrent_rec=1,
    valid=False, has_3tr=False`).
  - **P1 #2a/b (unsafe recovery cleanup):** Both `SecurityException` during recovery and a 0-byte
    empty `.json` journal deleted the last good Stage-1 backup (`backups=[], unsaved=[],
    survived=False`).
  - **P1 #3a/b (missing per-Shot lock coverage):** `Save As` PDF during slow Stage-2 write exported a
    16-byte invalid file; `listRecentShots()` returned `shotId=null` so renaming during OCR in SAF
    bypassed the lock (`had_shotId=False, upgraded=False, has_3tr=False`).
- **All 10 IMP re-check fixes implemented:**
  - **P1 #1:** Process-scoped `AppRuntime` (`ioExecutor`, `ocrExecutor`, once-per-process
    `ensureProcessStartup` strictly at the head of `ioExecutor`, never in `:ocr`) + shared
    `MediaStoreSaver.upgradeLock` serializing `upgradePdfIfUnchanged` and `recoverInterruptedUpgrades`.
  - **P1 #2:** `probeUriExistence` distinguishes `EXISTS`, `CONFIRMED_MISSING`, `SECURITY_ERROR`,
    and `UNKNOWN_ERROR`; `fd.sync()` before journal rename and target truncate; safe recovery rescues
    to `filesDir/unsaved/` with SHA-256 verification on `SECURITY_ERROR` or corrupt/empty journal and
    keeps the backup on transient `UNKNOWN_ERROR`.
  - **P1 #3:** `ActiveShotRegistry` URI/localFile lookup + `listRecentShots` attaches `shotId` across
    all sources; per-Shot lock covers `exportPdfAs`, rename, trash, delete, `startCropFromShot`, and
    `UnsavedRecovery.recoverAll` (which re-checks existence and clears `localFile = null`).
  - **P2 #4:** `IccValidator` rejects CLUT profiles (`A2B0`/`A2B1`/`A2B2`/`B2A0`) and validates
    `rTRC`/`gTRC`/`bTRC` (`curv`/`para`) against `ColorSpace.Rgb.eotf`.
  - **P2 #5:** `CropOverlayScreen` preserves grab offset (`cornerImagePoint`) for zero-jump corner
    dragging and restricts `Modifier.systemGestureExclusion` to a <= 196 dp band.
  - **P2 #6:** `closePreview()` clears active preview state; `cropReturnScreen` tracks Crop origin so
    Cancel returns to Home when launched via Crop-first.
  - **P2 #7:** Startup cleanup deletes stale `shot_*`, `export_*`, `crop_*`, `ingest_*`, orphan
    backups, and `unsaved/` temp files.
  - **P2 #8:** Streaming JPEG/WebP ICC header parsing (no full-file `readBytes()`), row-block
    streaming decode via `BitmapRegionDecoder` across all 8 EXIF orientations (<= 4 MiB strip) with
    `BitmapFactory` fallback, localized Stage-2 failure notice (`notice_ocr_save_failed`), and
    `MainViewModel.classifyIngestError` / `matchesShotIdentity`.
  - **P2 #9:** Hardened `AT02`–`AT07` checks (including real Android DocumentsUI SAF folder grant,
    multi-point dark-mode check, real `MainViewModel`/`AppRuntime` concurrency check, and real UI
    error banner assertion).
  - **P2 #10:** API 30+ `listRecentShots()` also lists app-owned `Download/PandaShot` PDFs (from
    Android 10 upgrades), MediaStore rename collision queries the item's actual `RELATIVE_PATH`, and
    `docs/plan/android-owner-checklist.md` documents the Android 10 vs 11+ folder split.
- **Two bonus real bugs caught & fixed during multi-API testing:**
  - **Android 11 `CropOverlayScreen.kt` mid-drag gesture cancellation:** On API 30, the combined
    crop hint + dimensions label dropped from 2 lines to 1 line mid-drag, shrinking `bottomBar` and
    restarting `.pointerInput(...)`. Fixed by separating the static `crop_hint` (`maxLines = 2`)
    from a dedicated single-line dimensions `Text` (`maxLines = 1`) and moving layout values to
    `rememberUpdatedState` with `.pointerInput(fullW, fullH)`.
  - **Android 10 `MediaStoreSaver.kt` unowned-file collision retry:** On API 29 Scoped Storage,
    `queryExistingDisplayNames` cannot see unowned/previous-install rows in `Download/PandaShot`, so
    `MediaStore.insert` returned `null` (`SQLiteConstraintException`) instead of advancing the
    no-overwrite suffix. Added `allocateNameAndInsert` with bounded collision retry (`64` retries)
    while keeping immediate rethrow on non-collision/write errors, covered by 3 new unit tests in
    `ViewModelLogicTest`.
- **All 4 Finding 9 negative mutation proofs PASS (each mutated build caught by its hardened check and cleanly restored):**
  - `corner_grab_jump` (re-verified post-`CropOverlayScreen` fix on API 35): caught by `AT05`
    (`Off-center corner grab jumped! delta=37x38, expected ~46x46`).
  - `missing_error_banner_at04`: caught by `AT04` (`Corrupted input did NOT display 'Could not read' error banner in UI!`).
  - `forced_light_theme_at07`: caught by `AT07` (`Dark mode screen is still bright! median_luma=249.2`).
  - `merged_ocr_queue_at03b`: caught by `AT03b` (`rename_ok=False, second_save_elapsed_ms=10057`).
- **Final Rust & Kotlin unit tests (exact final code):**
  - `crates/pandashot-core`: `cargo test` **5/5 PASS**.
  - `src-tauri`: `cargo test` **36/36 PASS**.
  - `android`: `./gradlew --no-daemon testDebugUnitTest` (`CropMathTest`, `DeletePolicyTest`,
    `IccValidatorTest`, `ImageMetadataTest`, `ViewModelLogicTest`) **BUILD SUCCESSFUL**.
- **Full `AT01`–`AT08` multi-API emulator sweeps on exact final code (all 27 runs PASS, 0 emulators left running):**
  - **Android 10 (`pandashot_api29`, API 29):** `AT01`, `AT02`, `AT03a`, `AT03b`, `AT04`, `AT05`,
    `AT06` (real DocumentsUI SAF grant + explicit Delete confirmation dialog), `AT07`, `AT08`
    (Airplane-Mode signed release APK + real Delete confirmation dialog) **ALL PASS**.
  - **Android 11 (`pandashot_api30`, API 30):** `AT01`, `AT02`, `AT03a`, `AT03b`, `AT04`, `AT05`
    (real touch swipe + zero-jump corner drag + gesture-nav left-edge exclusion), `AT06` (real
    Delete -> MediaStore Trash `IS_TRASHED=1` + real DocumentsUI SAF grant + Android 10 upgrade
    folder listing), `AT07`, `AT08` (Airplane-Mode signed release APK + real Delete -> Trash) **ALL PASS**.
  - **Android 15 (`pandashot_api35`, API 35):** `AT01`, `AT02`, `AT03a`, `AT03b`, `AT04`, `AT05`,
    `AT06`, `AT07`, `AT08` (Airplane-Mode signed release APK + real Delete -> Trash) **ALL PASS**.
- **Final signed release artifacts (bit-identical across all 3 `AT08` builds, `index.html` untouched):**
  - `dist-release/PandaShot-Android.apk`: `57,331,452` bytes, SHA-256 `198601f25074c57f124698c91ce11e1e47a04228a6def89f664f4983419d33b3`
  - `dist-release/PandaShot-Android.aab`: `20,897,513` bytes, SHA-256 `dc3740a3d639af2a2176bc7696da68bbc0247c09629f67819484927a2cf24a59`
- **NOT TESTED:** Real physical Android phone (pending `docs/plan/android-owner-checklist.md`),
  `armeabi-v7a` 32-bit device runtime (compiled, 16 KB aligned, and audited with `llvm-readelf`
  only), Android tablets, Huawei tablets (HarmonyOS / EMUI), HEIC photos on a real phone, and real
  Windows compilation of `src-tauri/`.

## Post-full-IMP progress & verification (2027-01-01 — paused before API 30 finish & API 29 sweep)

Independent read-only audit `docs/plan/android-imp-full-result.md` returned **AMBER** (no P0, 3 P1,
12 P2). Owner approved fixing Findings `#1`–`#13` and `#15` (deferring Finding `#14` demo video
re-recording). Committed and pushed on `android-milestone` above `1088d09`; `index.html` is
untouched (not merged to `main`).

- **Implemented fixes (`#1`–`#13` + `#15`):**
  - **P1 `#1` (widget layouts):** Added `res/layout/widget_pandashot_medium.xml`, tightened
    `widget_pandashot_compact.xml` & `widget_pandashot.xml` (fixing real `250×150 dp` 4×2 clipping
    caught by `AT10`), and updated `PandaShotWidgetProvider` to use `SizeF` size map on API 31+ and
    dual landscape/portrait `RemoteViews` on API 29–30 (`< 125 dp` compact, `125–214 dp` medium with
    Latest saved + Share, `>= 215 dp` full) plus `uiMode` + per-widget options in `lastRenderKey`.
  - **P1 `#2` (Screenshots folder link):** `ScreenshotsFolderHelper` opens `DCIM/Screenshots` on
    Samsung/Xiaomi/Redmi/POCO (`Pictures/Screenshots` elsewhere), EN/TR/FR dialogs name both folders,
    and Settings warns immediately when a linked folder has no images yet.
  - **P1 `#3` (permanent checks & mutations):** Added `checks/android_t09_share_sheet.py` (`AT09`)
    and `checks/android_t10_widget.py` (`AT10`), wired both into `checks/run-android.sh`, and added
    debug-only probes (`read_clipboard`, `share_sheet_probe`, `inspect_exports`, `widget_probe`,
    `screenshots_probe`).
  - **P2 `#4` (slow-OCR PDF share):** Added `AppRuntime.shareExecutor`, `ActiveShotRegistry` OCR
    completion latches (`awaitOcrFinished`), waiting hint in `ShareSheet`, and waiting banner in
    `MainViewModel.prepareShareFile`.
  - **P2 `#5` (multi-window settings race):** Added `settingsLock` and atomic
    `AppSettings.update` (reload-modify-fsync-rename) plus `reloadSettingsFromDisk()` on resume.
  - **P2 `#6` (permission lifecycle):** Added `computeReleaseFlags` / `releaseUriPermissionIfUnused`
    on Unlink, Change Folder, and Reset (keeping shared read permission if custom save folder uses
    the same URI), and split `LatestScreenshotResult.Unavailable` into `PermissionLost` vs
    `TransientError`.
  - **P2 `#7` (clean shared titles):** Applied `ScreenshotsFolderHelper.cleanScreenshotTitle` to
    `ACTION_SEND` `EXTRA_SUBJECT` and added support for `"Screenshot (date)"`, `"at"` timestamps,
    Turkish `"Ekran görüntüsü"`, and French `"Capture d'écran"`.
  - **P2 `#8` (0-word status):** Added `textChecked` and `resolvePreviewStatusRes` +
    `MainViewModel.buildStage2PreviewState` so 0-word PDFs show `"No text found"` consistently
    before and after reopening.
  - **P2 `#9` (ShareSheet scroll):** Added `verticalScroll(rememberScrollState())` and `FlowRow`
    format chips.
  - **P2 `#10` (Convert Latest safety):** Persisted `pendingConvertAfterFolderLink` across
    rotation, blocked repeat taps while `busySaving`, deduplicated unchanged screenshots via
    `lastConvertedScreenshotKey`/`lastConvertedShotUri`, and called `cancelCrop()` before starting.
  - **P2 `#11` (tall crop edge protection):** Added `CropMath.computeEdgeExclusionBands` and
    4 corner `.systemGestureExclusion` bands (`<= 192 dp` per edge), verified on a `1080×1800`
    tall selection under gesture navigation in `AT05`.
  - **P2 `#12` (memory & broadcast bounds):** Converted `PdfTextExtractor` to seekable
    `FileChannel` slicing with 4 MB compressed / 8 MB inflated / 24 MB fallback caps and moved
    `PandaShotWidgetProvider` onto dedicated `AppRuntime.widgetExecutor`.
  - **P2 `#13` (export retention):** Removed `"exports"` from blind startup deletion and added
    `AppRuntime.pruneExpiredExportDirs` keeping exports `< 24h`.
  - **P2 `#15` (docs):** Updated `docs/plan/android-owner-checklist.md`, this file, and
    `Prompts/manager_prompt_RESUME.md`.
- **Unit tests (final code):**
  - `crates/pandashot-core`: `cargo test` **5/5 PASS**.
  - `src-tauri`: `cargo test` **36/36 PASS**.
  - `android`: `./gradlew --no-daemon testDebugUnitTest testReleaseUnitTest assembleDebug`
    **BUILD SUCCESSFUL** (includes 110 MB sparse PDF extraction, 12 MB zlib bomb rejection, 24h
    export retention, widget height tiers, 0-word preview status, OEM defaults, permission release
    flags, and 4-corner exclusion math).
- **Mutation proofs on API 35 (caught & restored):**
  - `AT09` (bypass `cleanScreenshotTitle` on `ACTION_SEND` subject): caught
    (`Finding #7 FAIL: ACTION_SEND subject was not cleaned: 'Screenshot (Jan 1, 2027 6-14-16 PM) 2027-01-01 22.20.pdf'`).
  - `AT10` (return `compact` for `MEDIUM_MIN_HEIGHT_DP` in `buildSizeMapForTest`): caught
    (`Finding #1 FAIL: Portrait widget hid Latest/Share: {'case': 'common_5x2_port', 'tier': 'COMPACT', 'latest_visible': False, 'share_visible': False}`).
- **Multi-API emulator status (paused cleanly when owner closed session):**
  - **Android 15 (`pandashot_api35`, API 35): 11/11 PASS** (`AT01`, `AT02`, `AT03a`, `AT03b`,
    `AT04`, `AT05` incl. 4-corner tall gesture-nav check, `AT06`, `AT07`, `AT09`, `AT10` incl.
    widget open/share & exact URI Unlink, `AT08`).
  - **Android 11 (`pandashot_api30`, API 30): 9/11 PASS** (`AT01`–`AT07`, `AT09` PASS). `AT10`
    passed widget responsive layout (8 cases), `widgetExecutor` (0 ms), concurrent settings,
    `TransientError`/`PermissionLost`, and OEM URIs, and failed only in the `DocumentsUI` test
    navigation helper looking for `Documents/PS_Empty_SS`. Helper hardened in
    `checks/android_t10_widget.py`; `AT10` re-run & `AT08` paused for next session.
  - **Android 10 (`pandashot_api29`, API 29): NOT YET RUN** on today's code.
- **Latest signed release artifacts (from API 35 `AT08`, `index.html` untouched):**
  - `dist-release/PandaShot-Android.apk`: `57,507,533` bytes, SHA-256
    `fe06bf1ee3b633d147a74c169d91ca097ceba4c337f482c9edbe164a7d2b7dbd`
  - `dist-release/PandaShot-Android.aab`: `20,970,221` bytes, SHA-256
    `0bb6985007200f27b872c72816ccd85d1108e69a6e8690315f39b39182c8c0e4`
- **NOT TESTED / PENDING:** API 30 `AT10` re-run + `AT08`, full API 29 `AT01`–`AT10` + `AT08`,
  real physical Android phone (`docs/plan/android-owner-checklist.md`), live Gmail & Google Drive
  apps on a phone, `armeabi-v7a` 32-bit device runtime, Android tablets, Huawei tablets, HEIC
  photos on a real phone, Windows compilation of `src-tauri/`, and Finding `#14` demo video
  re-recording.
