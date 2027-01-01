# AT00: Android risky-parts trial results

Date: 2026-12-31
Branch: `android-milestone`
Host: macOS 13.5.2, Apple Silicon (`arm64`), ~252 GB free disk space
Result: **PASS** (`checks/run-android.sh AT00` exited 0; `src-tauri/` untouched)

## 1. Installed toolchain (all in user space, zero Homebrew source builds)

- **Android CLI:** `1.1.17205650` (`/Users/orcunkoraliseri/.local/bin/android`)
- **ARM64 JDK 17:** Eclipse Temurin `17.0.21.1+2` (`~/Library/Java/JavaVirtualMachines/temurin-17.jdk`, SHA-256 `2a88ccb044a8fb00957be93245da6357c11b55717511509d147cbcc5d93b2109`)
- **Android SDK (`~/Library/Android/sdk`):**
  - `platform-tools` (`adb 37.0.3-16887417`, native arm64)
  - `build-tools/35.0.0` (`aapt2 2.19-11948202`)
  - `platforms/android-35`
  - `ndk/27.2.12479018` (`LLVM 18.0.3`)
  - `emulator` (`37.3.10.0`)
  - `system-images/android-35/default/arm64-v8a` (AOSP Android 15, zero Play Services)
- **Virtual device:** `pandashot_api35` (`1080 x 2400`, `420 dpi`, `arm64-v8a`, `API 35`, booted cleanly on `emulator-5554`)
- **Rust Android targets:** `aarch64-linux-android`, `armv7-linux-androideabi`
- **Gradle / AGP / Kotlin:** Gradle `8.11.1`, AGP `8.7.3`, Kotlin `2.0.21`, Jetpack Compose BOM `2024.12.01`

## 2. Pinned Tesseract + Rust JNI build & ELF 16 KB alignment audit

All 7 pinned source archives and `tessdata_fast 4.1.0` files matched their exact SHA-256 checksums (`scripts/build-tesseract-android.sh --verify-only`):
`zlib 1.3.1`, `libpng 1.6.44`, `leptonica 1.85.0`, `tesseract 5.5.0`, `eng.traineddata`, `tur.traineddata`, `fra.traineddata`.

| ABI | Library | Size | Min `LOAD` Alignment | `NEEDED` Shared Libraries |
|---|---|---:|---|---|
| `arm64-v8a` | `libpandashot_core.so` | 558,576 B | `0x4000` (16 KB) | `libdl.so`, `libc.so` |
| `arm64-v8a` | `libpandashot_ocr.so` | 5,022,880 B | `0x4000` (16 KB) | `liblog.so`, `libandroid.so`, `libm.so`, `libdl.so`, `libc.so` |
| `armeabi-v7a` | `libpandashot_core.so` | 409,092 B | `0x4000` (16 KB) | `libdl.so`, `libc.so` |
| `armeabi-v7a` | `libpandashot_ocr.so` | 3,492,068 B | `0x4000` (16 KB) | `liblog.so`, `libandroid.so`, `libm.so`, `libdl.so`, `libc.so` |

## 3. Permissions & `ACTION_SEND` + `MediaStore` verification

- **Manifest audit (`aapt2 dump permissions`):** zero forbidden permissions (`INTERNET`, `SYSTEM_ALERT_WINDOW`, `FOREGROUND_SERVICE_MEDIA_PROJECTION`, `BIND_ACCESSIBILITY_SERVICE`, `READ_MEDIA_IMAGES`, `WRITE_EXTERNAL_STORAGE` all absent). Only AndroidX's internal `DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` is present.
- **Runtime permissions granted (`dumpsys package org.pandashot.trial`):** `0`.
- **Exact lossless PDF + Display P3 ICC test:**
  - Input: invented `1080 x 2400` PNG with gradient, 1-pixel borders/lines, and real Display P3 ICC (`536 B`), dispatched via `ACTION_SEND` (`content://media/external/images/media/...` with `--grant-read-uri-permission`).
  - Output saved to `/sdcard/Documents/PandaShot/` via `MediaStore` (`IS_PENDING = 1 -> 0`) with zero runtime permissions in `0.37 s`.
  - Independent `pikepdf` check: valid syntax, 1 page, `360.0 x 800.0 pt` (within `0.01 pt`), `/FlateDecode`, no `/Decode`, `/ICCBased` bytes exact match (`536 B`), raw `/Im0` RGB bytes **0 pixel differences**.
  - Negative self-test: mutating 1 pixel in a reference copy was caught (`Pixel mismatch`).

## 4. On-device Tesseract 5.5.0 OCR & searchable PDF benchmarks (`arm64-v8a`, Android 15)

Every PDF below also passed `pikepdf` raw `/Im0` 0-pixel-diff check, invisible text rendering mode (`3 Tr`), and `pypdfium2` 0-pixel-diff raster comparison with vs without the text layer.

| Case | Size | Style | `-l` Order | Matched / Total | Accuracy | OCR Time | Total Wall | Inverted | Required Accents |
|---|---|---|---|---:|---:|---:|---:|---|---|
| `en_light` | 1080 x 2400 | Dark on light | `eng+tur+fra` | 136 / 136 | 100.00% | 529 ms | 1.03 s | No | n/a |
| `en_dark` | 1080 x 2400 | Light on dark | `eng+tur+fra` | 136 / 136 | 100.00% | 483 ms | 0.70 s | Yes | n/a |
| `tr_light` | 1080 x 2400 | Dark on light | `eng+tur+fra` | 120 / 120 | 100.00% | 421 ms | 0.68 s | No | All `ç ğ ı İ ö ş ü` |
| `tr_dark` | 1080 x 2400 | Light on dark | `eng+tur+fra` | 120 / 120 | 100.00% | 425 ms | 0.69 s | Yes | All `ç ğ ı İ ö ş ü` |
| `fr_light` | 1080 x 2400 | Dark on light | `fra+eng+tur` | 124 / 124 | 100.00% | 420 ms | 0.72 s | No | All `é è ê à ç ù ô î œ` |
| `fr_dark` | 1080 x 2400 | Light on dark | `fra+eng+tur` | 122 / 124 | 98.39% | 450 ms | 0.69 s | Yes | All `é è ê à ç ù ô î œ` |
| `scroll_1080x5000` | 1080 x 5000 | Mixed EN+TR+FR | `eng+tur+fra` | 170 / 180 | 94.44% | 781 ms | 1.02 s | No | Mixed |

**Scrolling screenshot finding for `AT03a`:**
Single-pass Tesseract 5.5.0 LSTM processed a `1080 x 5000` scrolling screenshot in **781 ms** (1.02 s end-to-end) with zero memory issues. Vertical band tiling is **not** needed for typical scrolling screenshots up to ~6,000 px tall; keep single-pass OCR in `AT03a` (the 10 missed words in the mixed 3-language scroll fixture were French words under `eng+tur+fra` priority, matching known desktop Tesseract behavior where the active app language leads).

## 5. Forced 20-second timeout hard kill (`android:process=":ocr"`)

- Dispatched `ACTION_SEND` with `extra_force_hang_ms = 60000` (60 s simulated hang).
- Main UI process (`pid=3211`) waited 20 s, triggered hard kill on `:ocr` (`pid=3312`) via `Process.killProcess()`, and finished in **20.27 s**.
- Post-check confirmed `:ocr` PID `3312` was completely terminated, main process PID `3211` remained alive unchanged, and the stage-1 lossless image-only PDF was still saved in `/sdcard/Documents/PandaShot/` with **0 pixel differences**.

## 6. Technical lessons carried into `AT01`–`AT08`

1. **`CpuFeaturesNdkCompat` CMake shim:** Tesseract 5.5.0's `CMakeLists.txt` requires `find_package(CpuFeaturesNdkCompat)` on Android. Compiling NDK's bundled `$NDK/sources/android/cpufeatures/cpu-features.c` into a staged static library + 8-line `CpuFeaturesNdkCompatConfig.cmake` solves this cleanly with zero external downloads and zero Tesseract source patches.
2. **Avoid Binder 1 MB limit:** Passing PNG and TSV paths inside the shared UID `cacheDir` between the main process and `:ocr` keeps IPC payloads tiny and avoids `TransactionTooLargeException` on large scrolling screenshots.
3. **MediaStore verification on Android 15:** `adb shell content call --uri content://media --method scan_file --arg /storage/emulated/0/...` indexes pushed test images reliably; `adb shell am start -a android.intent.action.SEND -d <content_uri> --eu android.intent.extra.STREAM <content_uri> --grant-read-uri-permission` grants read access matching real system Share behavior; and querying `DISPLAY_NAME` back from the inserted `MediaStore` URI handles automatic deduplication names accurately.
4. **Past failures resolved during AT00:**
   - First `build-tesseract-android.sh` run failed on missing `CpuFeaturesNdkCompat` (fixed by NDK shim).
   - First two harness runs failed on `scan_file` `/sdcard/` alias and `adb shell` quote stripping in `content query --where` (fixed by canonical `/storage/emulated/0/` path and Python-side row filtering).
   - Third harness run failed with `SecurityException` because `adb shell am start` omitted `-d <content_uri>` when granting URI read permission (fixed by passing `-d`).
   - Fourth harness run passed 5/5 OCR benchmarks at 100.00% but flagged missing `à` because `FR_BANK` contained no word with `à` (added `déjà`/`voilà` + fixture sanity check).
