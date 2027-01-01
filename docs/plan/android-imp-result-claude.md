# Android milestone: IMP review result

- **Reviewer:** Claude (Opus 5.6), independent read-only IMP supervisor
- **Date:** 2026-12-31
- **Branch:** `android-milestone` (uncommitted working tree)
- **Review prompt:** `Prompts/android_imp_prompt.md`
- **Verdict:** **AMBER**

## 1. Summary

The PNG-to-PDF path, the shared desktop code and the release permissions look sound. Delete, screen
rotation and wide-colour JPEGs are broken in ways the automated checks miss, so fix P0 items 1–3
before phone testing.

Method: findings come from reading the code and Android's published source. Nothing was built,
installed or run, and none of the bugs was reproduced on a device or emulator.

## 2. Findings

Kotlin paths are under `android/app/src/main/java/org/pandashot/android/` unless stated otherwise.

### P0: must fix before release

**1. Delete erases the PDF at once, with no Trash and no question (Android 11+).**
- Where: `MainActivity.kt:524-533`, `core/ShotRepository.kt:226`, `ui/ShotPreviewScreen.kt:218`
- Cause: `createTrashRequest` accepts only images, video, audio and, in newer versions, playlists
  and subtitles. It rejects PDFs; `runCatching` hides the error and the code deletes permanently.
- Source: `createRequest` in
  [MediaProvider.java](https://android.googlesource.com/platform/packages/providers/MediaProvider/+/refs/heads/android15-release/src/com/android/providers/media/MediaProvider.java)
- Fix: set `IS_TRASHED=1` directly on the app's own file. Remove the permanent-delete fallback at
  `core/ShotRepository.kt:243`. If Trash fails, ask first.
- Verify: tap the real Delete button on API 30 and 35, then check the item is in Trash.

**2. Rotating the phone after sharing saves the screenshot again.**
- Where: `MainActivity.kt:254`, `android/app/src/main/AndroidManifest.xml:12-15`
- Cause: `onCreate` processes the same share intent each time the activity is recreated. A theme
  change does it too, and the first-launch language setup (`MainActivity.kt:163`) probably does.
  The open preview or crop is also lost.
- Fix: process each share once; keep screen state and work in a `ViewModel`.
- Verify: share on a fresh install, rotate twice, and expect exactly one PDF.

**3. Wide-colour (Display P3) JPEG and WebP images get wrong colours.**
- Where: `core/ImageMetadata.kt:67`, `core/ImageMetadata.kt:82-87`
- Cause: `getPixels` converts pixels to sRGB, but the PDF still carries the original P3 profile.
  PNG is not affected.
- Source: [`Bitmap.getPixels`](https://developer.android.com/reference/android/graphics/Bitmap#getPixels(int[],%20int,%20int,%20int,%20int,%20int,%20int))
- Fix: copy raw pixels with `copyPixelsToBuffer`, respecting `rowBytes`. Attach the profile only if
  it is RGB and matches the bitmap; otherwise convert to sRGB and drop it.
- Verify: compare pixels for P3, sRGB and CMYK JPEGs.

### P1: should fix now

**4. Shots in a custom folder cannot be renamed or deleted, and never appear in Recent Shots.**
- Where: `core/ShotRepository.kt:53-99`, `:203-216`, `:250`
- Cause: MediaStore calls are used on folder-picker (SAF) files.
- Fix: list, rename and delete with `DocumentsContract`; store the new URI after a rename; confirm
  before deleting.
- Verify: run all three actions in a chosen folder.

**5. The app stalls while text is being read.**
- Where: `MainActivity.kt:80`, `:302`, `:507`, `:588`
- Cause: one worker thread does everything, so Rename, Save As, Area Shot and a second share can
  wait 20 seconds or more.
- Fix: use a separate OCR queue, plus a per-Shot lock around rename, delete and upgrade.
- Verify: force a slow recognition, then rename and share again.

**6. An interrupted final save can destroy the only PDF.**
- Where: `core/MediaStoreSaver.kt:218-222`
- Cause: the good file is truncated (`"wt"`) before the new one is written. A full disk or a killed
  app leaves it broken.
- Fix: keep a private backup until the write is verified, restore it on error, and recover at next
  launch.
- Verify: inject a write failure and a process kill.

**7. The system Back gesture leaves the app from Preview, Crop and Settings.**
- Where: `MainActivity.kt:165-250` (no `BackHandler` anywhere)
- Fix: add a `BackHandler` for each screen; from Crop it should cancel and delete the temporary file.
- Verify: press Back on every screen.

**8. Area Shot can select the wrong area.**
- Where: `ui/CropOverlayScreen.kt:56-67`, `:159-164`; `MainActivity.kt:443`
- Cause: with "crop before saving" on, an EXIF-rotated JPEG is shown unrotated but cropped after
  rotation. Separately, `detectDragGestures` reports the start only after the finger has moved past
  the touch slop, so the first corner is offset. There are no handles, though the owner checklist
  mentions them.
- Fix: convert to an upright PNG before showing it, start from the first touch point, and add corner
  handles.
- Verify: real swipes on an EXIF-rotated image.

**9. A text-recognition crash can leave "Reading text…" on screen forever.**
- Where: `ocr/OcrClient.kt:178`, `:197`; `MainActivity.kt:394-398`
- Cause: the exception is shown on the Home screen and the preview status is never reset.
- Fix: turn these errors into a failed `OcrOutcome` and always clear the running state.
- Verify: kill the `:ocr` process just before the request.

**10. The checks pass while these features are broken.**
- Where: `checks/android_t06_preview_actions.py:109` with
  `android/app/src/debug/java/org/pandashot/android/DebugTestActivity.kt:360`;
  `checks/android_t02_pdf.py:327`; `checks/android_t08_release.py:147-149`
- Cause: AT06 calls a different delete function from the real button. AT02 skips JPEG pixel
  comparison. AT08 looks only at the newest PDF, so it misses duplicates.
- Fix: drive the real buttons, compare pixels and count files.
- Verify: the new checks must fail on the current build.

### P2: follow-up

**11. Some messages stay in English, and dark mode is incomplete.**
- Where: `core/ShotProcessor.kt:171`, `:210`; `core/ShotRepository.kt:195-215`; `MainActivity.kt:166`
- Cause: error text is hardcoded. The app always uses light colours, so status-bar icons may be hard
  to see in dark mode.
- Fix: move messages to the string files and add a dark colour scheme.
- Verify: trigger each error in Turkish and French, in dark mode.

**12. Trial files would be committed.**
- Where: `.gitignore`, `spike/android-trial/app/src/main/`, `.idea/`
- Cause: about 19 MB of trial libraries and language data, plus editor files, are not ignored.
- Fix: ignore `.idea/` and the trial's `jniLibs/` and `assets/tessdata/`.
- Verify: `git ls-files -o --exclude-standard`.

## 3. Answers to the 12 questions

1. **Pixels:** PNG is exact for 8-bit opaque images, and the page-size limit is correct. JPEG and
   WebP are not (3).
2. **Desktop:** no break found; the moved code matches and the old import paths still work. Windows
   still needs a real build.
3. **Text recognition:** process isolation and the 20-second stop are sound. Queueing, crash handling
   and the final overwrite are not (5, 6, 9).
4. **Android versions:** the tile, picker and language base class are correct. Trash and screen
   recreation are not (1, 2).
5. **Crop:** the maths and four drag directions are correct. Rotation and the drag start are not (8).
6. **Storage:** `unsaved/` recovery does not overwrite and deletes only after a successful copy.
   Custom folders are incomplete (4), and upgrades are unsafe (6).
7. **Languages:** the main Turkish and French text reads well, and switching is set up correctly.
   Errors stay in English (11), and AT07 has no 360 dp clipping proof for every screen.
8. **Release security:** the test screen is debug-only and no forbidden permission is declared. Code
   shrinking is off, so R8 cannot break the native calls.
9. **Native builds:** source downloads are hash-pinned and no licence conflict was found. The scripts
   pick the newest installed NDK, so builds are not strictly reproducible.
10. **Weak checks:** yes, see 10. AT05 also bypasses real finger gestures.
11. **Repo:** clean up item 12 first. No keystore or PDF was found among the files to be committed.
12. **Readiness:** fix 1–3 before phone testing, and 4–10 before public release. `index.html` is
    unchanged.

## 4. Not verified

- None of these bugs was reproduced on a device or emulator.
- The reported test passes were not rerun. The APK and AAB SHA-256 values do match the prompt.
- Real phones, Android 10, 32-bit phones and a Windows build remain untested.

## 5. Fix Handoff Prompt

```text
On branch android-milestone, fix the IMP findings below. Details, file paths and
line numbers are in docs/plan/android-imp-result-claude.md. Do not commit, push,
or touch index.html. For each fix, first add a check that fails on current code.

P0
1. Delete: for owned MediaStore PDFs on API 30+, set IS_TRASHED=1 directly
   instead of createTrashRequest. Never fall back to permanent delete without
   confirmation; remove that fallback in moveOwnedMediaToTrash.
2. Handle each SEND/tile intent once across recreation. Move screen state and
   work to a ViewModel. Rotation, theme and first-run locale changes must
   leave exactly one PDF and keep Preview/Crop open.
3. ImageMetadata: replace getPixels with copyPixelsToBuffer (respect rowBytes).
   Attach ICC only if RGB and matching the bitmap's color space; otherwise
   convert to sRGB and omit ICC. Test P3, sRGB and CMYK JPEG, and P3 WebP.

P1
4. SAF folder: list, rename and delete through DocumentsContract; store the URI
   returned by rename; confirm permanent deletes; show these in Recent Shots.
5. Separate the OCR queue from UI/file work. Add a per-shot lock covering
   rename, delete and Stage-2 upgrade; track renamed unsaved files too.
6. Stage-2 upgrade: keep a private backup until the new bytes are verified;
   restore on failure and on next launch after a process kill.
7. Add BackHandler for Preview, Crop, Settings and Licenses.
8. Crop: normalize non-PNG input to an upright PNG before display; start the
   drag at the initial down position; add corner handles.
9. Convert OCR IPC exceptions into a failed OcrOutcome; always clear "running".
10. Checks: AT06 must tap the real Delete button; AT02 must compare JPEG
    pixels; AT04/AT08 must assert exactly one new PDF per share; AT05 must use
    real swipes; AT07 must check every screen at 360 dp.

P2
11. Move hardcoded user-facing errors to EN/TR/FR strings; add a dark scheme
    with correct system-bar icon contrast.
12. Ignore .idea/ and spike/android-trial/app/src/main/{jniLibs,assets/tessdata}/.

Then run AT00-AT08, all Rust and Kotlin tests, and repackage. Also run on an
API 29 and an API 30 emulator. Report results, new SHA-256 values, and anything
not tested.
```
