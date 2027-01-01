# Android milestone: full IMP audit and video review

- **Reviewer:** Claude (Opus 5.6), independent read-only IMP supervisor
- **Date:** 2027-01-01
- **Branch:** `android-milestone`, uncommitted working tree on top of `1088d09`
- **Review prompt:** `Prompts/android_full_imp_prompt.md`
- **Verdict:** **AMBER**

## 1. Summary

The core is solid: I found no P0, no data-loss path in normal use, and no permission or network leak.
Three P1 items remain in today's wave: the widget picks the wrong layout on common phone sizes, the
Screenshots link starts in the wrong folder on some brands, and the new code has no Android 10/11 run.

Method: I read the code, checks, release files and sampled video frames. Nothing was built, installed
or run, and no finding was reproduced on a device.

## 2. Findings

Kotlin paths are under `android/app/src/main/java/org/pandashot/android/`; `res/` is
`android/app/src/main/res/`.

### P1: fix before real-phone or public release

**1. The widget hides or squeezes its content on common phone sizes.**
- Where: `widget/PandaShotWidgetProvider.kt:30`, `:122-124`; `res/layout/widget_pandashot.xml:52-57`
- Cause: the layout is chosen from `OPTION_APPWIDGET_MIN_HEIGHT`, which is the lower bound and normally
  the landscape height. Google's table gives a 5x2 widget on a Pixel 4 as 220 dp high in portrait and
  117 dp in landscape. 117 is below the 130 dp limit, so the compact layout is used even in portrait.
- In practice: the "Latest saved" row and its Share button may never appear. In the other direction, the
  full layout needs about 214 dp, so a height of 130-213 dp squeezes the two main buttons.
  The emulator has unusually tall cells, so video `10` does not show this.
- Source: [Provide flexible widget layouts](https://developer.android.com/develop/ui/views/appwidgets/layouts)
- Fix: on API 31+, pass `RemoteViews` a size-to-layout map; on API 29-30, pass separate landscape
  and portrait views. Use the full layout only from about 215 dp, and add a medium one below it.
- Verify: on a Pixel 4-size emulator, place the widget at 5x2 and 4x2 in both orientations. The Share
  icon must be visible in portrait and no label may be cut.

**2. Linking Screenshots starts in the wrong place on some brands.**
- Where: `core/ScreenshotsFolderHelper.kt:44-51`, `MainActivity.kt:381-385`,
  `res/values/strings.xml` (`widget_link_dialog_body`)
- Cause: the picker always opens at `Pictures/Screenshots`. Samsung and Xiaomi commonly use
  `DCIM/Screenshots`, and the dialog does not say where to look.
- In practice: the picker opens somewhere else, and the user may link the wrong folder or give up.
  Linking `DCIM` itself finds nothing, because subfolders are not searched.
- Fix: start at `DCIM/Screenshots` for those brands, name both locations in the dialog, and after
  linking warn if the folder has no images.
- Verify: on a Samsung or Xiaomi phone, link from the widget without prior knowledge. On an emulator,
  repeat with only `DCIM/Screenshots` present.

**3. Today's features have no permanent check and no Android 10/11 run.**
- Where: `checks/android_t00_trial.py` to `checks/android_t08_release.py`, `checks/run-android.sh`
- Cause: no check mentions the widget, the share sheet, text copying or the Screenshots link.
  `AT01`-`AT05` and `AT07` were not rerun, and API 29/30 were not run at all.
- In practice: a later edit can break these features while every check stays green.
- Fix: add `AT09` (share sheet, all three formats, filename, copied text, Share during text reading) and
  `AT10` (widget add, link, convert, open, share, resize, language, lost folder permission).
- Verify: run `AT01`-`AT10` on API 29, 30 and 35. Break one feature on purpose; its check must fail.

### P2: follow-up

**4. Sharing during text reading sends a PDF without searchable text.**
- Where: `core/ShareHelper.kt:78-85`, `ui/ShareSheet.kt:109-151`
- Cause: the lock prevents a half-written file, but not sharing the first, image-only version. Only the
  Copy text row mentions that reading is still running.
- Fix: for PDF, wait for text reading with a short status, or show "Text is not ready yet" in the sheet.
- Verify: slow down recognition, share at once, and check that the PDF has text or the notice appeared.

**5. A second PandaShot window can erase newer settings.**
- Where: `MainViewModel.kt:316-322`, `MainActivity.kt:160`
- Cause: each window keeps its own copy of all settings and writes the whole copy back. It reloads
  only when created.
- In practice: link Screenshots in one window, then use Save As in an older one opened by Share. The
  link disappears. A custom save folder can be lost the same way.
- Fix: read the file again inside `updateSettings`, under one shared lock, before applying the change.
- Verify: open two windows, change the folder in one and the Save As format in the other; both must stay.

**6. Unlink keeps the folder access, and a brief error removes the link.**
- Where: `MainActivity.kt:255-260`, `MainViewModel.kt:230-238`,
  `core/ScreenshotsFolderHelper.kt:133-134`, `:166-168`
- Cause: `releasePersistableUriPermission` is never called. Separately, every error counts as
  "unavailable" and clears the saved link.
- In practice: after Unlink, PandaShot can still read all screenshots. A temporary storage error forces
  the user to link again.
- Fix: release the access on Unlink and Change Folder, unless the save folder uses the same one. Clear
  the link only when the permission is really gone.
- Verify: after Unlink, `persistedUriPermissions` has no Screenshots entry. Simulate one failed query;
  the link must stay.

**7. Screenshots shared from Android get long, repeated names.**
- Where: `MainActivity.kt:364-366`; video `08` from 11.4s; video `09` throughout
- Cause: the widget cleans titles, but the Share route uses Android's subject unchanged.
- In practice: "Screenshot (Jan 1, 2027 6-14-16 PM) 2027-01-01 18.14.pdf" has two dates and is cut in
  the title bar. This is the main route. Turkish and French screenshot names are also not cleaned.
- Fix: clean the subject too, and recognise this format plus "Ekran görüntüsü" and "Capture d'écran".
- Verify: share a system screenshot and expect "Screen 2027-01-01 18.14.pdf". Add unit tests.

**8. An image without text is called "Searchable · 0 words".**
- Where: `MainViewModel.kt:475-480`, `ui/ShotPreviewScreen.kt:150-154`; video `06` from 0.6s to 18.0s
- Cause: "searchable" means the second save worked, not that words were found. Reopening the same
  Shot shows "Image only".
- Fix: require at least one word; otherwise show "No text found".
- Verify: save a blank image; the label must be the same before and after reopening.

**9. The share sheet cannot scroll.**
- Where: `ui/ShareSheet.kt:63-68`
- Cause: its column has no vertical scroll. In landscape, or with large text, the content is taller
  than the screen.
- In practice: Copy text, and possibly More apps, cannot be reached.
- Fix: add `verticalScroll(rememberScrollState())`.
- Verify: at 360 dp in landscape, and at 200% font size, reach and tap every row.

**10. Convert Latest can be lost or duplicated.**
- Where: `MainActivity.kt:81`, `:131-132`; `MainViewModel.kt:202-242`
- Cause: the "convert after linking" flag lives only in the Activity. Nothing remembers the last
  converted screenshot or blocks a second tap. An open crop is also dropped without cancelling.
- In practice: rotating in the folder picker links the folder but converts nothing. Two taps make two
  PDFs.
- Fix: save the flag in instance state, ignore taps while busy, open the existing PDF for an unchanged
  screenshot, and call `cancelCrop` first.
- Verify: rotate inside the picker, tap Convert twice quickly, and tap it during a crop.

**11. The crop edge protection misses the corners.**
- Where: `ui/CropOverlayScreen.kt:183-190`
- Cause: the protected band is 196 dp high around the middle of the selection. On a tall selection, the
  corner handles sit outside it.
- In practice: dragging a corner from the screen edge can still count as Back and discard the crop.
  This is a remaining part of Round-2 finding 5.
- Fix: protect a smaller area around each corner, within Android's 200 dp limit per edge.
- Verify: with gesture navigation, drag all four corners of a full-width, tall selection.

**12. Text copying and widget updates lack safe limits.**
- Where: `core/PdfTextExtractor.kt:36-41`, `:163-183`; `widget/PandaShotWidgetProvider.kt:224-234`
- Cause: the whole PDF is loaded into memory, and unpacking has no size limit. Widget updates wait
  behind all other file work, although Android limits how long a broadcast may run.
- In practice: a very large PDF shows "Image only" because the memory error is hidden. A widget update
  behind a huge image can time out.
- Fix: read only the needed parts through a file descriptor, cap unpacked text at a few MB, and give
  widget updates their own queue.
- Verify: open a PDF above 100 MB, a crafted highly compressed PDF, and resize the widget during a long
  save.

**13. A pending attachment can be deleted.**
- Where: `core/AppRuntime.kt:49-53`, `:92-94`
- Cause: process start deletes the whole `exports` folder.
- In practice: if Android closes PandaShot while an email or upload still needs the file, reopening
  PandaShot can remove it.
- Fix: at start, delete only export folders older than 24 hours.
- Verify: share, kill PandaShot, reopen it, then send the email.

**14. Several demo videos do not show what the guide says.**
- Where: videos `01`-`07` and `09`; details in section 4
- In practice: `01` and `03` show screens that have since changed, `06` shows a failed crop, and `09`
  never opens Gmail or Drive.
- Fix: record `01`-`07` again with the current build, and `09` on a phone with both apps.
- Verify: compare each new video with its line in the guide.

**15. The documents are behind the code.**
- Where: `docs/plan/android-owner-checklist.md`, `docs/plan/android-milestone.md`,
  `Prompts/manager_prompt_RESUME.md`
- Cause: none describes the share sheet or widget.
- Fix: add both, with phone steps for Gmail, Drive, folder linking, widget sizes and Unlink.
- Verify: follow the checklist on a phone without other notes.

## 3. Answers to Questions 1-14

1. **MOSTLY CLOSED.** Findings 1-4, 6-8 and 10 are fixed in the code I read, and today's edits did not
   undo them. Finding 5 is partly open (11); for finding 9 I confirmed the main check repairs only.
2. **PARTIAL.** Locking, filenames, read access, app visibility and missing-app messages are sound.
   Gaps are early sharing (4), scrolling (9) and cleanup (13); with many email apps and no Gmail, the
   chooser may not list them all.
3. **PARTIAL.** Turkish, French and paired characters decode correctly, and unknown PDFs return no text.
   Memory limits are missing (12). Taking the lock would be a cheap safeguard, but extraction already
   waits until text reading ends.
4. **PARTIAL.** Tap actions, request codes, history and rotation guards, and language updates are
   correct. Layout choice (1) and the shared queue (12) need work.
5. **PARTIAL.** Hidden, pending, trashed, empty and non-image files are skipped, and crop-first is
   respected. Folder location (2), link handling (6), names (7) and repeat taps (10) remain.
6. **GOOD.** I found no new defect in exact pixels, colour profiles, process isolation or crash
   recovery. Only the crop edge issue remains (11).
7. **PARTIAL.** The version-specific calls I read are guarded or safely ignored on older Android.
   This is by reading only; API 29/30 still need a run (3).
8. **GOOD.** The signed APK requests only its own internal permission and contains no debug component.
   R8 shrinking is off (`android/app/build.gradle.kts:53`), so it cannot strip anything; add keep rules
   and retest if it is enabled later. Unlink should release access (6).
9. **MOSTLY GOOD.** All new strings exist in three languages and read naturally; French "Convertir" omits
   "latest", but its subtitle explains it. Widget and share sheet fit are open (1, 9).
10. **GOOD.** Desktop files re-export the shared core, today's wave changes neither, and `index.html`
    matches `main`. Windows was not compiled.
11. **PARTIAL.** The repaired crop, rotation and dark-mode checks now test real results. Rerun
    everything on all three Android versions and add two checks (3).
12. **PARTIAL.** Videos `01`-`07` are sharp and unclipped, but several are outdated or miss their
    promised action (14). Video `04` is too short to follow.
13. **PARTIAL.** Videos `08` and `10` show real, working flows; after setup, conversion takes one tap.
    Video `09` shows the sheet and copying well, but not Gmail or Drive (14).
14. **NOT GREEN.** Fix findings 1-3 first. There is no P0, so private phone testing with unimportant
    images can start now; no keystore, PDF or build output appears among the untracked files.

## 4. Per-video scorecard

Method for every video: evenly spaced frames viewed as images (20 per video, 10 for `04`).
Movement between frames was not seen.

- **01 Share and Preview: RE-RECORD.** Clear preview with 54 words. Rename opens at 15.7s but nothing is
  renamed. At 22.7s the old share screen shows "1000000443" instead of the filename.
- **02 Area Shot: RE-RECORD.** Result is correct with 48 words. No corner movement is visible from 4.2s
  to 16.3s, and the crop includes the area outside the card.
- **03 Settings and Languages: RE-RECORD.** All three languages switch cleanly. The new widget section is
  missing, and nothing changes after 19.1s.
- **04 Turkish Dark OCR: RE-RECORD.** Recognition finishes with 29 words by 2.1s. At 3.7s it is too short,
  and only the picture is dark; the app is in light mode and English.
- **05 French OCR and Save As: RE-RECORD.** Recognition shows 42 words. The Save As window stays open from
  9.4s to the end, with no format change or save.
- **06 Rename and Delete: RE-RECORD.** Rename and "Moved to Trash" work. The Shot is a blank strip
  labelled "Searchable · 0 words", and no delete question appears on this Android version.
- **07 Picker and Recent: RE-RECORD.** List and photo picker look good. No photo is chosen, and the crop
  switch stays off in every sampled frame.
- **08 Browser Receipt: PASS for private use.** The full route works with 76 words. The filename is too
  long (7), and "PandaShot Trial" and "WebView Browser Tester" should not appear in public.
- **09 Share Menu: PARTIAL.** Formats, filename and copied text are clear. Drive says it is not installed,
  and neither Gmail nor Drive is opened.
- **10 Home-Screen Widget: PASS for private use.** Adding, linking, converting and sharing are clear. The
  tall emulator grid hides finding 1, and the first Shot is named "(1)" although the list was empty.

## 5. Not verified

- All 10 videos were inspected, by sampled frames only.
- No check, unit test or build was run. The reported passes are taken from the prompt.
- APK and AAB SHA-256 values match the prompt, the APK signature verifies, and no main source file is
  newer than the APK. I did not repeat the 16 KB alignment or network-code scans.
- The Samsung and Xiaomi folder location is general knowledge, not tested here.
- I did not fully read the native OCR bridge, Rust internals, debug harness or every check script.
- Real phones, Gmail, Drive, HEIC photos, 32-bit phones, tablets and Windows remain untested.
- The `imp-supervisor-review` skill is not installed, so the prompt's format was used.

## 6. Fix Handoff Prompt

```text
On branch android-milestone, fix the findings in
docs/plan/android-imp-full-result.md. It has the file paths, line numbers and
verification steps. Do not commit, push, or touch index.html or main.

P1
1. Widget: stop choosing the layout from OPTION_APPWIDGET_MIN_HEIGHT alone.
   API 31+: RemoteViews size map. API 29-30: landscape + portrait RemoteViews.
   Full layout only from about 215 dp; add a medium layout that keeps the
   Latest saved row and Share icon.
2. Screenshots link: start at DCIM/Screenshots on Samsung and Xiaomi, name
   both possible folders in the EN/TR/FR dialog, and warn when the linked
   folder has no images.
3. Add AT09 (share sheet) and AT10 (widget and Screenshots link). Prove each
   fails when its feature is broken on purpose.

P2
4. Share PDF during OCR: wait, or clearly say the text is not ready.
5. updateSettings: reload from disk under a process-wide lock, then apply.
6. Release the persisted permission on Unlink/Change unless the save folder
   uses it. Clear the link only when permission is really lost.
7. Clean ACTION_SEND subjects; support "Screenshot (date)", Turkish and French.
8. Show "No text found" when the word count is 0.
9. Make ShareSheet scroll vertically.
10. Save the convert-after-link flag, block repeat taps, open the existing PDF
    for an unchanged screenshot, and cancel an open crop properly.
11. Apply systemGestureExclusion around the corner handles.
12. Bound PdfTextExtractor memory and inflate size; use a separate widget queue.
13. At startup, delete only export folders older than 24 hours.
14. Re-record videos 01-07 with the final build. Record 09 on a device with
    Gmail and Drive.
15. Update the owner checklist, milestone document and manager prompt.

Then run AT01-AT10 on API 29, 30 and 35, plus all Kotlin and Rust tests, and
repackage. Report results, new SHA-256 values, and anything not tested.
```
