# Android milestone: IMP re-check result

- **Reviewer:** Claude (Opus 5.6), independent read-only IMP supervisor
- **Date:** 2026-12-31
- **Branch:** `android-milestone` (uncommitted working tree)
- **Review prompt:** `Prompts/android_imp_recheck_prompt.md`
- **Verdict:** **AMBER**

## 1. Summary

The three original P0 defects are fixed in the code, and I found no new P0. Three P1 gaps remain in
crash recovery and file locking; each can damage or lose a file in rare timing, so fix them before
public release.

Method: findings come from reading the code, the checks, the finished APK and Android's published
source. Nothing was built, installed or run, and none of the findings below was reproduced.

## 2. Findings

Kotlin paths are under `android/app/src/main/java/org/pandashot/android/` unless stated otherwise.

### P1: fix before public release

**1. A second PandaShot window can disturb the first one's work.**
- Where: `MainViewModel.kt:75-89`, `android/app/src/main/AndroidManifest.xml:15`
- Cause: each new `MainViewModel` deletes temporary files and runs upgrade recovery at once.
  `singleTop` still allows several `MainActivity` instances in different tasks, for example one
  opened from the launcher and one opened by Share from another app.
- In practice:
  - The new window deletes the first window's open crop image, or a share still being read.
  - If the first window is replacing its PDF at that moment, recovery writes to the same file. The
    PDF can end up damaged with its backup already deleted.
  - The same can happen after leaving the app during text reading and reopening it, because
    `onCleared` (`:483-488`) lets queued work continue.
- Source: [Tasks and the back stack](https://developer.android.com/guide/components/activities/tasks-and-back-stack)
- Fix: run cleanup and recovery once per process, before any work starts. Guard recovery and
  `upgradePdfIfUnchanged` with one shared lock.
- Verify: open Crop from one task and share from another; the first crop must survive. Then start a
  second instance during a deliberately slow Stage-2 write; the PDF must stay valid.

**2. Startup recovery can delete the only good copy.**
- Where: `core/MediaStoreSaver.kt:391-395`, `:413-417`, `:459-463`
- Cause: `exists()` returns false for every error, including lost folder permission or a storage
  provider that is not ready. Recovery treats that as "the user deleted it" and removes the backup.
  An unreadable journal also removes the backup, and the journal is not synced to disk (`:325`).
- In practice: the phone dies during the final save and the folder is unavailable at next launch.
  The PDF is broken and the good copy is gone.
- Fix: discard the backup only when the file is confirmed missing. For any other error, keep it or
  move it to `unsaved/`. Sync the journal before truncating the PDF.
- Verify: leave a truncated PDF plus backup, make the provider throw `SecurityException`, relaunch,
  and expect the backup to survive. Repeat with an empty journal.

**3. The per-Shot lock does not cover every path.**
- Where: `core/ShotProcessor.kt:77-78`, `core/ShotRepository.kt:51-60`, `:96-105`, `:149-157`,
  `:188-206`; `MainViewModel.kt:311-318`; `core/UnsavedRecovery.kt:77-98`
- Cause: Shots opened from Recent Shots have no `shotId`, so the lock is skipped. Save As, Area Shot
  and unsaved recovery never take it.
- In practice:
  - Save As as PDF during the final write can copy half a file and still report success.
  - Renaming a custom-folder or unsaved Shot from Recent Shots during text reading leaves it without
    searchable text.
  - A Shot reopened from Recent Shots shows no "Reading text" status.
- Fix: look up the active Shot by URI when listing, and take the lock in export, crop and recovery.
- Verify: pause the Stage-2 write, run Save As, and expect a valid PDF. Rename from Recent Shots
  during recognition and expect searchable text.

### P2: follow-up

**4. Some colour profiles can still be mismatched.**
- Where: `core/ImageMetadata.kt:268-274`, `core/IccValidator.kt:67`
- Cause: only the colour matrix is compared, not the brightness curve. When Android cannot represent
  a profile's curve, it uses the sRGB curve with the same matrix, so the check passes and the
  original profile is attached to changed pixels.
- Source: `computeOutputColorSpace` in
  [SkAndroidCodec.cpp](https://android.googlesource.com/platform/external/skia/+/refs/heads/android15-release/src/codec/SkAndroidCodec.cpp)
- Fix: also compare the curves; otherwise convert to sRGB and drop the profile.
- Verify: a JPEG with P3 primaries and an unusual table curve.

**5. Crop can be cancelled or jump by accident.**
- Where: `ui/CropOverlayScreen.kt:165-213`, `MainActivity.kt:166`
- Cause: the crop area does not exclude the system edge gesture, so a drag from the screen edge can
  count as Back and discard the crop. A corner also jumps to the finger, by up to 28 dp.
- Fix: add `systemGestureExclusion` (Android limits its height) and keep the grab offset.
- Verify: with gesture navigation, drag a full-width image from its left edge; grab a corner
  slightly off centre.

**6. The wrong Shot can appear.**
- Where: `MainViewModel.kt:109-121`, `:400`
- Cause: `closePreview` keeps `activeShot`, so cancelling a later shared crop opens the old Preview.
  In rename, two missing `shotId` values count as equal, so a slow rename can replace the Shot now
  on screen.
- Fix: clear `activeShot` on close, record where Crop was opened from, and ignore null IDs.
- Verify: open and close a Shot, share with crop-first on, cancel, and expect Home.

**7. Private copies can stay behind after a crash.**
- Where: `MainViewModel.kt:82-89`, `core/MediaStoreSaver.kt:304-337`, `:381`
- Cause: cleanup misses `shot_*` and `export_*` folders. Backups without a journal are never
  removed.
- Fix: add both folders and orphan backups to the once-per-process cleanup in item 1.
- Verify: kill the app during recognition, relaunch, and list its private folders.

**8. Some failures are silent or described wrongly.**
- Where: `core/ShotProcessor.kt:347-358`, `MainViewModel.kt:207-217`, `core/ImageMetadata.kt:157-223`
- Cause: a failed final write shows no notice. Any save error, including full storage or low memory,
  says the image is unsupported. Large JPEGs hold several full copies in memory, so a very long
  screenshot may fail.
- Fix: add a notice for failed upgrades, a separate storage or memory message, and copy pixels in
  row blocks.
- Verify: inject a write failure through the real screen, and share a 1440 x 20000 JPEG.

**9. Some checks can still pass wrongly.**
- `checks/android_t05_areashot.py:224`: compares width with height on a diagonal swipe. A slop
  offset affects both equally, so `diff=0px` proves nothing.
- `checks/android_t04_share_shot.py:241`: accepts the app title in place of the error message.
- `checks/android_t04_share_shot.py:161-172`: rotates only after text reading ends, and never during
  Crop.
- `checks/android_t07_settings_i18n.py:237-239`: a failed match only runs `pass`.
- `checks/android_t07_settings_i18n.py:285`: judges dark mode from one background pixel.
- `android/app/src/debug/java/org/pandashot/android/DebugTestActivity.kt:378-411`: tests its own
  queues, not those in `MainViewModel`.
- `DebugTestActivity.kt:459-538`: uses the app's own folder provider, so real folder permission is
  not tested.
- Fix: compare the swipe with its expected size and position, require the error text, and drive the
  real screens for the rest.
- Verify: put each old bug back temporarily; its check must fail.

**10. Android 10 folder details.**
- Where: `core/ShotRepository.kt:113`, `docs/plan/android-owner-checklist.md:8`
- Cause: after an upgrade from Android 10 to 11, Shots in `Download/PandaShot` leave Recent Shots
  (the files stay on the phone). The checklist names only `Documents/PandaShot`.
- Fix: list both folders on API 30+, and mention the Android 10 folder in the checklist.
- Verify: place an app-owned PDF in `Download/PandaShot` on API 30.

## 3. Answers to Questions 1-12

1. **FIXED.** `IS_TRASHED` is set directly with no silent permanent delete, and Android 10 asks
   first. The upgrade edge case is item 10.
2. **PARTIAL.** Recreation, history relaunch and new intents no longer duplicate saves by design,
   and the ViewModel holds no `Activity`. Several windows can still interfere (1).
3. **PARTIAL.** Row stride, alpha, CMYK and all eight EXIF mappings read correctly. The curve check
   and large-image memory remain (4, 8).
4. **FIXED.** Listing, collision refusal, new-URI tracking and delete confirmation are in place.
   Real folder permission was not tested (9).
5. **PARTIAL.** The queues are separate and I found no deadlock. The lock has gaps (3).
6. **PARTIAL.** A normal write failure restores the original. Recovery is not guaranteed in every
   case, and backups are not always cleaned (1, 2, 7).
7. **PARTIAL.** Back works on all four screens and deletes the crop file. Cancel can open an old
   Preview (6).
8. **FIXED.** The first touch point, four corners and upright EXIF image are correct in code. Edge
   gestures and corner jump are follow-ups (5).
9. **FIXED.** Every bind, send, timeout and parse failure returns a result, and the status is
   always reset. I found no path that leaves "Reading text" stuck.
10. **PARTIAL.** Real buttons, pixel comparison and PDF counts are now used. Item 9 lists the
    remaining loopholes.
11. **FIXED.** I found no hardcoded English message, and the Turkish and French text reads well.
    Dark colours and bar icons are set correctly in code, but contrast was not measured.
12. **FIXED.** No editor files, trial binaries, keystore or PDF would be committed, `index.html` is
    unchanged, and no debug component is in the release APK. The build is **not GREEN**: manual
    testing with unimportant images can start, but fix items 1-3 before release.

## 4. Not verified

- The reported test passes were not rerun, and no finding was reproduced on a device or emulator.
- The APK and AAB SHA-256 values match the prompt. The APK signature verifies, and no main source
  file is newer than the APK.
- HEIC photos: Android and the EXIF step might both rotate them. Test one on the phone.
- Real phones, 32-bit phones and a Windows build remain untested.
- The `imp-supervisor-review` skill is not installed, so the prompt's report format was used.

## 5. Fix Handoff Prompt

```text
On branch android-milestone, fix the re-check findings below. Details, file
paths and line numbers are in docs/plan/android-imp-recheck-result-claude.md.
Do not commit, push, or touch index.html. For each P1, first add a check that
fails on the current code.

P1
1. Run cache cleanup and recoverInterruptedUpgrades once per process, not per
   MainViewModel. Share one lock between recovery and upgradePdfIfUnchanged.
   Test two MainActivity instances in different tasks: an open crop must
   survive, and a slow Stage-2 write must leave a valid PDF.
2. In recovery, discard a backup only when the target is confirmed missing.
   On SecurityException, provider errors or an unreadable journal, keep it or
   move it to unsaved/. fsync the journal before truncating the target.
3. Resolve shotId by URI for items from Recent Shots. Take the per-Shot lock in
   exportPdfAs, startCropFromShot and UnsavedRecovery.recoverAll, and update
   the registry when recovery moves a file.

P2
4. Compare ICC tone curves as well as the matrix; otherwise use sRGB, no ICC.
5. Crop: add systemGestureExclusion and keep the corner grab offset.
6. Clear activeShot in closePreview, return from Crop to where it was opened,
   and never match two null shotIds in renameShot.
7. Clean shot_*, export_* and orphan upgrade backups at process start.
8. Show a notice when the Stage-2 write fails, separate storage and memory
   errors from "unsupported image", and copy bitmap pixels in row blocks.
9. Repair the checks listed in finding 9. Prove each one fails when the old
   bug is put back temporarily.
10. On API 30+, also list app-owned PDFs in Download/PandaShot. Add the
    Android 10 folder to the owner checklist.

Then run AT01-AT08 on API 29, 30 and 35, all Rust and Kotlin tests, and
repackage. Report results, new SHA-256 values, and anything not tested.
```
