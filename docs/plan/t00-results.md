# T00 Results: Trial of the Four Risky Parts

**Date:** 2026-12-26 / 2026-12-27  
**Status:** **DONE** — All automated T00 checks passed (`./checks/run.sh T00` exit `0`), `spike/helper-trial/` passed all four suites (a–d) plus permission inheritance and panel-in-picture negative check with `0` unexpected stop timeouts, all 5 consecutive `checks/t00_capture.py` runs passed exact pixel/ICC checks (`4/5` post-rebuild `stop_timed_out=true` audited: exact image, process gone, `replayd` stopped within 2 s of exit), and T00(c) was confirmed by the owner on 2026-12-26. Past failures (`PID 15332`, `PID 17483`, first-run TCC denial, pre-Option-A `±1` diffs) are preserved below.

## Environment

- **OS:** macOS 13.5.2 (Build `22G91`), Apple Silicon (Apple M2 Pro, Rosetta 2 active)
- **Developer tools:** Command Line Tools only (`/Library/Developer/CommandLineTools`, SDK 13.3, Apple clang 14.0.3, Swift 5.8.1); full Xcode is not active
- **Display:** Built-in Liquid Retina XDR Display, 3024 x 1964 pixels (1512 x 982 points at 2x), calibrated ICC color space (`Color LCD`, 4,032 bytes, SHA-256 prefix `0742be78e099a553...`, `CGColorSpace.name == nil`)
- **Toolchains:** Rust 1.100.0 (`aarch64-apple-darwin` and `x86_64-apple-darwin` installed), Node 24.24.0, npm 11.21.3, CMake 4.3.0, Ninja 1.13.2, uv 0.13.9
- **Signing identity:** `"pdfShot Local Dev"` (leaf SHA-1 `8415606c2c219735974b7a411c02abc4d0aaff6c`)
- **Check scripts (unchanged, verified SHA-256):**
  - `checks/t00_capture.py`: `dd9a6d13df26fd3aaab31e61b8aeb32127848d183a232cd15167b3e8664e1f81`
  - `checks/run.sh`: `d6cda502ec9ad3089143543ee325ea56d64ee5ac27ab48b0b3f7e3b4afae3f14`

## (a) Minimal Tauri 2 Universal App Without Full Xcode

- **Result:** **PASS** (from latest `./checks/run.sh T00`, exit `0`)
- **Spike:** `spike/tauri-trial/` (`@tauri-apps/cli` v2, `tauri` 2.13.1, minimal static HTML, `minimumSystemVersion: "13.0"`)
- **Built bundle:** `spike/tauri-trial/src-tauri/target/universal-apple-darwin/release/bundle/macos/PandaShotT00Trial.app` (18.80 MiB)
- **Architectures (`lipo -archs`):** `x86_64 arm64`
- **Minimum macOS:** `Info.plist` `LSMinimumSystemVersion = 13.0`; `otool -l` shows `minos 13.0` for both `arm64` and `x86_64`
- **Startup check:** Launched via `open -n` (native, lived >= 2 s and exited cleanly) and `arch -x86_64` (Rosetta); both passed.
- **Negative self-test:** Single-architecture binary rejected by the arch check.
- **Note for T01:** Full Xcode is **not** required to build a universal Tauri 2 macOS `.app` bundle here.

## (b) ScreenCaptureKit Exact Capture, Own-Window Exclusion, Helper Process, and Rebuild Persistence

- **Result:** **PASS** (exact `0` pixel diffs and `4,032 B` matching ICC on every capture; all `stop_timed_out=true` occurrences in `checks/t00_capture.py` and `run.sh T00` audited per Owner Decision 3: image exact, process gone, and `replayd` logged stream stop within 2 s of exit).

### Helper-Process Trial (`spike/helper-trial/`, Owner Decisions 3 & 4)

- **Setup:** Signed universal (`arm64` + `x86_64`, `macos13.0`) parent app `spike/helper-trial/build/PandaShotHelperTrial.app` (`org.pandashot.t00-helper-trial`) with a visible bright-magenta nonactivating raised panel (`RGB(235, 50, 245)` at `mainMenuWindow + 150`), spawning `Contents/MacOS/pandashot-helper-trial-worker` directly via `Foundation.Process` (not `open`).
- **Permission inheritance (Owner Decision 4):**
  - Initial probe before granting permission: both helper (`PID 23469`) and parent direct probe returned `SCStreamErrorDomain (-3801) The user declined TCCs for application, window, display capture`.
  - Owner granted Screen Recording **only** to `PandaShotHelperTrial.app` (not the helper binary).
  - Subsequent probe: helper inherited parent permission and passed (`0 pixel diffs, ICC equal (4032 bytes)`, `stop_ms=1.84 ms`, `stop_timed_out=false`). **Decision 4 fallback was NOT needed.**
- **Negative self-test (panel in picture):** With panel hidden (`ref.png`) vs shown (`with_panel_ref.png`), exact comparator rejected the shown-panel image (`diff_pixels=134400`, `max_diff=225`, `first_diff=(1272,842) ref=(235, 234, 234) cand=(235, 50, 245)`).
- **Earlier trial bug fixed:** First run had the magenta panel at `.statusWindow` (level 25), below `PatternWindow`'s `mainMenuWindow + 50`; the negative self-test caught it (`center=(20, 20, 20)`). Raised trial panel to `mainMenuWindow + 150`.
- **Suite results (`spike/helper-trial/run_trial.py`, log `spike/helper-trial/out/trial-log.jsonl`):**
  - **(a) 30 captures from one open parent:** `30/30` exact (`0` diffs, `4,032 B` ICC), `stop_timeouts=0`, `min=1.14 ms`, `max=28.12 ms`.
  - **(b) 10 quit/rebuild/sign/start/capture rounds (new SHA-256 each round):** `10/10` exact (`0` diffs, `4,032 B` ICC), `stop_timeouts=0`, `min=1.47 ms`, `max=1.78 ms`.
  - **(c) 3 captures exiting without calling `stopCapture` (`_exit(0)`):** `3/3` exact, helper exited cleanly (`exit_code=0`), `replayd` logged `applicationDisconnected` / `stopAllStreamsWithError:` within `2.0 s` of exit (`PID 24932`: `-0.031 s`, `PID 24939`: `-0.030 s`, `PID 24946`: `-0.029 s` relative to parent's `terminationHandler` timestamp). Post-suite normal capture `c_post`: exact (`stop_ms=2.41 ms`).
  - **(d) 3 captures hanging after `IMAGE_READY` (force-ended 5 s later):** `3/3` exact, all force-ended (`5s_after_image_ready`), `replayd` logged `applicationDisconnected` / `stopAllStreamsWithError:` within `2.0 s` of exit (`PID 24966`: `-0.042 s`, `PID 24979`: `-0.038 s`, `PID 24995`: `-0.040 s`). Post-suite normal capture `d_post`: exact (`stop_ms=2.05 ms`).
  - **Total unexpected stop timeouts in helper trial:** `0`.

### 5 Consecutive `checks/t00_capture.py` Runs & Final `checks/run.sh T00`

- **5 consecutive `checks/t00_capture.py` runs (lines 33–42 of `spike/capture-trial/out/stop-log.jsonl`):**
  - All `5/5` printed `PASS` with `0 pixel diffs` and equal `4,032 B` ICC for both `capture1` (with visible window) and `capture2` (post-rebuild).
  - `capture1` (all 5): `stop_timed_out=false`, `stop_ms` in `1.42–1.55 ms`.
  - `capture2` (post-rebuild): Run 3 (`PID 25317`) clean (`stop_ms=1.46 ms`); Runs 1, 2, 4, 5 hit `stop_timed_out=true` (all audited: process dead, exact image, `replayd` stopped stream within 2.0 s):
    - Run 1 `PID 25144`: `stop_ms=1570.34`, `alive=False`, `replayd` `Stopped stream` delta `-0.019 s`
    - Run 2 `PID 25227`: `stop_ms=1571.99`, `alive=False`, `replayd` `Stopped stream` delta `-0.019 s`
    - Run 4 `PID 25399`: `stop_ms=1570.78`, `alive=False`, `replayd` `Stopped stream` delta `-0.021 s`
    - Run 5 `PID 25503`: `stop_ms=1574.33`, `alive=False`, `replayd` `Stopped stream` delta `-0.021 s`
- **Final `./checks/run.sh T00` (exit `0`, lines 43–44 of `stop-log.jsonl`):**
  - `T00(a)` PASS, `T00(d)` PASS (`1.625 s` arm64 / `2.025 s` Rosetta / `1.719 s` inv arm64 / `2.161 s` inv Rosetta), `T00(b)` PASS (`0` diffs, `4,032 B` ICC), `T00(c)` automated PASS (`layer=25`, `app_is_active=False`, frontmost stayed `com.apple.finder`).
  - `capture1` `PID 26273`: `stop_ms=1.79 ms`, `stop_timed_out=false`.
  - `capture2` `PID 26313`: `stop_ms=1571.65 ms`, `stop_timed_out=true`, audited: `alive=False`, `replayd` `applicationDisconnected` at `00:21:31.164`, `Stopped stream` at `00:21:31.170` (`-0.022 s` relative to `00:21:31.186Z`).
- **Cumulative stop-timeout count in T00 (`spike/capture-trial` + `spike/helper-trial`):**
  - `spike/helper-trial`: `0` unexpected stop timeouts (46 normal captures + 2 post-suite normal captures; plus 6 intentional suite c/d exits).
  - `spike/capture-trial/out/stop-log.jsonl` (44 lines): `0` timeouts in 30-launch stress test, `1` timeout in prior `run.sh T00` (`PID 17483`), `4` timeouts in 5× `t00_capture.py` (`PID 25144, 25227, 25399, 25503`), `1` timeout in final `run.sh T00` (`PID 26313`) — plus `1` earlier indefinite hang (`PID 15332`, before 1.5 s limit). **Total: 6 bounded timeouts + 1 earlier hang in `capture-trial`, 0 unexpected timeouts in `helper-trial`.**

### Earlier Pre-Helper-Trial Option A Results (Preserved)
- **Option A approved for T00 only:** `checks/t00_capture.py` and `checks/run.sh` kept unchanged with no tolerance.
  - `CaptureTrial.swift` creates a `1x1` invisible, nonactivating, click-through `AnchorPanel` (`NSPanel`) for every capture, waits until `ScreenCaptureKit` lists it in `SCShareableContent` before capturing (failing clearly without capturing otherwise), excludes own app via `SCContentFilter`, and reads frame ICC from `kCVImageBufferICCProfileKey` with fallback to `kCVImageBufferCGColorSpaceKey` (reporting which source was used).
  - `PatternWindow.swift` draws Marker A and Marker B in the screen's own `CGColorSpace` and signals ready only after the window is on-screen and the display has settled (rest of pattern unchanged).

### Teardown Fix, 30-Launch Stress Test, and Latest `checks/run.sh T00` Result

- **Teardown changes applied to `spike/capture-trial/CaptureTrial.swift`:**
  - Keeps a strong reference to `SCStream` (`self.stream`) until `stopCapture`'s completion handler runs (only nilled inside the completion handler; left held on timeout so the process exits).
  - Waits for **both** the frame and `startCapture`'s completion handler without error before calling `stopCapture`.
  - Keeps the `12 s` timer active until teardown begins (error/timeout paths exit even if `startCapture` never returns).
  - Adds a `1.5 s` safety-net limit on `stopCapture`, guaranteeing status write, log append, and `NSApp.terminate(nil)` execute exactly once.
  - Writes `stop_timed_out`, `stop_error`, `stop_ms`, and `waited_for_start_handler` to status JSON and appends one JSONL line per exit (with `build_stamp`) to git-ignored `spike/capture-trial/out/stop-log.jsonl`.
- **30-launch stress test (`spike/capture-trial/stress_stop.py`, without `--show-window`, no rebuilds between launches):**
  - `launches_attempted`: `30/30`
  - `successes`: `30`
  - `stop_timeouts`: `0`
  - `stop_errors`: `0`
  - `other_failures`: `0`
  - `waited_for_start_handler_count`: `0`
  - `min_stop_ms`: `1.90`
  - `median_stop_ms`: `2.13`
  - `slowest_stop_ms`: `3.87` (launch 28)
- **Full `checks/run.sh T00` run after stress test (`exit 0`, T00(b) printed `PASS`, stopped on `stop-log.jsonl` audit):**
  - Reference stability: `0 pixel diffs, ICC equal (4032 bytes)`
  - `capture1` (`--show-window`, `PID 17450`, `build_stamp=20261226T231233Z-89F059F7-9BE9-4E5F-B886-9BF04CD34057`): `win_id=36172`, `center=(234, 51, 247)`, `anchor_window_id=36171`, `anchor_listed=true`, `anchor_poll_attempts=1`, `excluded_app_count=1`, `excluded_window_count=2`, `0 pixel diffs`, `ICC equal (4032 bytes)`, `frame_icc_source=kCVImageBufferCGColorSpaceKey`, `icc_source=kCVImageBufferCGColorSpaceKey`, `icc_matches_display=true`, `stop_timed_out=false`, `stop_error=null`, `stop_ms=2.30`, `waited_for_start_handler=false` (**PASS**).
  - Negative self-tests: rejected 1-step pixel diff, 1-byte ICC diff, and visible-window image (**PASS**).
  - Rebuild hash changed: `692036d7203e -> 1deae511c82b`.
  - `capture2` (post-rebuild, no `--show-window`, `PID 17483`, `build_stamp=20261226T231243Z-3B5526CD-1E72-41A8-9C0E-100FBFD61607`): `0 pixel diffs`, `ICC equal (4032 bytes)`, `ok=true`, `stop_called=true`, `stop_error=null`, `waited_for_start_handler=false`, **`stop_timed_out=true`**, **`stop_ms=1569.12`** (**FAIL** — safety net triggered exit; `checks/t00_capture.py` deleted `status2.json` temp dir and printed `PASS`, so only `stop-log.jsonl` caught the timeout).
- **5 consecutive `checks/t00_capture.py` runs:** Not started (stopped immediately on the `stop_timed_out=true` failure above).

### Earlier Run 4 Hang (`PID 15332`) vs New Post-Rebuild Timeout (`PID 17483`)

- **Earlier Option A 5-run sequence (before teardown fix):**
  - Full `checks/run.sh T00` passed (`0` diffs, `4,032 B` ICC); Runs 1/5, 2/5, and 3/5 of `checks/t00_capture.py` passed (`0` diffs, `4,032 B` ICC).
  - **Run 4/5** post-rebuild `capture2` (`PID 15332`) hit `subprocess.TimeoutExpired` after `15.0 s`. `sample` and unified logs showed Frame 1 arrived and the PNG saved at `23:02:18.832` (0.23 s after `startCapture`), `stopCapture` was called, `replayd` logged repeated `err=-16665 Client terminated the queue` messages, and `stopCapture`'s completion handler never fired — leaving `PID 15332` alive in `-[NSApplication run]` indefinitely (terminated cleanly only after owner approval before the rebuild/re-test).
  - Run 5/5 was not run.
- **New `replayd` unified log observations (both `PID 15332` and `PID 17483`):**
  - On `PID 15332` (`23:02:18.833`) **and** on `PID 17483` (`23:12:47.633`), at the exact moment `-[RPRecordingManager stop:streamData:withCompletionHandler:]` ran, `replayd` logged:
    - `+[RPConnectionManager uniqueClientIdentifierWithPID:]:118 using identifier from executablePath`
    - `-[RPRecordingManager getCallingConnectionClient]:770 no client found`
  - Neither `PID 17450` (`capture1`, `stop_ms=2.30 ms`) nor any of the 30 stress-test launches (no rebuild between launches) hit `"no client found"`.
  - On `PID 17483`, after the `1.5 s` limit exited the app at `23:12:49.210`, `replayd` detected `applicationDisconnected` (`23:12:49.211`) and stopped the stream via `stopAllStreamsWithError:` (`23:12:49.217–23:12:49.221`).
  - Keeping `self.stream` strongly referenced and waiting for `startCapture`'s completion handler (`waited_for_start_handler=false`) did **not** prevent the timeout, showing neither was the sole cause.
- **Cause (hypothesis):** Why `replayd` fell back to `executablePath` in `uniqueClientIdentifierWithPID:` and reported `no client found` on `stop` specifically after the in-place rebuild is a **hypothesis** (possibly a code-signature / client-lookup / LaunchServices race in `replayd` on macOS `13.5.2 (22G91)` after replacing a signed binary at the same path while the same bundle ID ran seconds earlier). It has not been proved against Apple's `replayd` internals.
- **Warning for T04:** Even when `SCStream` captures exact pixels, `SCStream.stopCapture`'s completion handler can hang on macOS `13.5.2 (22G91)` when `replayd` logs `no client found` (requiring a bounded teardown timer or alternative stop strategy).

### `±1` Pixel Difference Finding on macOS `13.5.2 (Build 22G91)`

- Before Option A, `SCStream` with no visible on-screen window excluded (`excluded_app_count=0`, or only an occluded `NSStatusItem`) differed from settled `screencapture -x` on `4,165,768 / 5,939,136` pixels (`70.14%`), `max_diff=1` (pure black had 7 unique triples), with equal `4,032 B` ICC.
- Early `screencapture -x` (`0.49 s–1.01 s` after `PatternWindow` launch) differed from settled captures (`>= 1.31 s`) on `3,899,626 / 5,939,136` pixels (`65.66%`), `max_diff=1`, settling to `0` diffs between `1.01 s` and `1.31 s`.
- Once any visible on-screen window (or Option A's `1x1` invisible `AnchorPanel`) was excluded via `SCContentFilter`, every completed capture produced `0 / 5,939,136` pixel diffs (`max_diff=0`) and equal `4,032 B` ICC.
- **Cause (hypothesis):** Any explanation involving WindowServer direct-scanout vs re-composited dithering paths is a **hypothesis** (not verified against Apple internals).

### First-Run Marker Colours (`A=(57, 17, 112), B=(70, 23, 118)`)

- **Proven cause:** In the very first run (before Screen Recording was granted to Antigravity), `tccd` (`com.apple.TCC:access`) denied `kTCCServiceScreenCapture` (`authValue=0, authReason=5`, `"Service kTCCServiceScreenCapture does not allow prompting; returning denied."`) for `/usr/sbin/screencapture` (`pid=9404`, responsible `com.google.antigravity`, `pid=7634`) at `2026-12-26 22:39:26.789`.
- Even when denied Screen Recording permission on macOS 13, `/usr/sbin/screencapture -x` still **exited `0`** and returned only the desktop wallpaper and menu bar, omitting `PatternWindow`. Rendering the active wallpaper (`/System/Library/Desktop Pictures/Monterey Graphic.heic`, Frame 1) at `3024 x 1964` in the display colour space gave `(57, 18, 112)` at `(140, 180)` and `(71, 23, 118)` at `(240, 180)`, matching observed `(57, 17, 112)` and `(70, 23, 118)` within 1 LSB.
- **Separate post-grant shift:** After permission was granted (`22:39:37`) and Antigravity restarted (`22:39:45`), `screencapture -x` read `A=(80, 171, 223), B=(212, 88, 43)` (instead of expected `(18, 173, 229), (229, 77, 18)`), caused by sRGB-to-display-colour-space conversion. Fixed in `PatternWindow.swift` by drawing Marker A/B directly in the screen's `CGColorSpace`.

## (c) Floating Nonactivating `NSPanel`

- **Automated check:** **PASS** (from latest `./checks/run.sh T00`, exit `0`)
  - `spike/panel-trial/build/PandaShotPanelTrial.app` compiled cleanly as universal `arm64` + `x86_64`.
  - Observed `kCGWindowLayer = 25` (`window_id=36174`).
  - Observed `app_is_active = false`; frontmost application stayed unchanged (`com.westbridge.stremio5-mac`).
  - Negative self-tests rejected `app_is_active = true`, `layer <= 0`, and stolen frontmost focus.
- **Manual full-screen confirmation:** **CONFIRMED BY OWNER (2026-12-26)** — *"the panel stayed visible over a full-screen app while typing continued there"*.
  - Note: unmodified `checks/run.sh` still prints `WAITING (OWNER)` for the manual panel line and exits `0` when automated checks pass (expected).

## (d) Universal Tesseract Build and OCR Benchmark

- **Result:** **PASS** (from latest `./checks/run.sh T00`, exit `0`)
- **Build script:** `scripts/build-tesseract.sh` (static-only build isolated from `/opt/homebrew`, `/usr/local`, and Miniconda)
- **Pinned versions built:** `zlib 1.3.1`, `libpng 1.6.44`, `leptonica 1.85.0`, `tesseract 5.5.0`, `tessdata_fast 4.1.0` (`eng.traineddata`, `tur.traineddata`) plus `tessdata/configs/` (including `tsv`).
- **Binary verification (`spike/tesseract-out/bin/tesseract`):**
  - `lipo -archs`: `x86_64 arm64`
  - `otool -arch arm64 -L` and `otool -arch x86_64 -L`: only `/usr/lib/libSystem.B.dylib` (`1319.100.3`) and `/usr/lib/libc++.1.dylib` (`1500.65.0`); no `/opt/homebrew` or non-system dylibs.
  - `otool -l` minimum OS: `minos 13.0` for both `arm64` and `x86_64`.
  - Negative self-tests: rejected single-arch, simulated `/opt/homebrew` dylib, and simulated `minos 14.0`.

### OCR Measurements (`3024 x 1964`, invented prose, `Arial.ttf` 24–36 px, `eng+tur --oem 1 --psm 3 --dpi 144`)

Input: **252 English words + 241 Turkish words = 493 words** (including `ç ğ ı İ ö ş ü Ç Ğ Ö Ş Ü`).  
Negative self-test: deliberately corrupted OCR scored **0.00%** (< 95%).

| Case | Arch | English | Turkish | Combined | Time (total) | OCR | Invert | `çğıİöşü` | Flags |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| Dark-on-light | `arm64` (native) | 252/252 (100.00%) | 230/241 (95.44%) | 97.77% | 1.589 s | 1.589 s | 0.000 s | All present | None |
| Dark-on-light | `x86_64` (Rosetta) | 252/252 (100.00%) | 230/241 (95.44%) | 97.77% | 2.056 s | 2.056 s | 0.000 s | All present | None |
| Light-on-dark (inverted) | `arm64` (native) | 252/252 (100.00%) | 230/241 (95.44%) | 97.77% | 1.765 s | 1.590 s | 0.175 s | All present | None |
| Light-on-dark (inverted) | `x86_64` (Rosetta) | 252/252 (100.00%) | 230/241 (95.44%) | 97.77% | 2.194 s | 2.035 s | 0.159 s | All present | None |

### Notes on OCR Results

- **Threshold check:** No case fell below 95% accuracy and no case exceeded 20 s (`1.589–2.194 s`). `tessdata_fast` is sufficient.
- **Turkish mismatch analysis:** All 11 mismatches came from the isolated space-separated specimen line `ç ğ ı İ ö ş ü Ç Ğ Ö Ş` being grouped/misread; **100% of Turkish prose words (230/230) matched accurately.**
- **Harmless stderr note:** Leptonica TIFF warnings (`Error in pixReadMemTiff: function not present`) appear on stderr even while succeeding with exit `0` and valid TSV output.
- **Config note for T03a:** Copying `share/tessdata/configs/` into bundled `tessdata/configs/` is required for TSV output.
