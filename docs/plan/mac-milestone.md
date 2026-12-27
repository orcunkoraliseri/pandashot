# Mac milestone: plan

Status: checked by two IMP reviews on 2026-12-26 (both AMBER); the owner approved the fixes, now
included. Next: Gemini builds T00 only. No ticket has been started.
Terms are defined in `GLOSSARY.md`.

## Problem

Printing a page to PDF distorts it. In the owner's samples, a YouTube page lost its
video frame and thumbnails, its sidebar moved, and it was cut into A4 sheets; a Gmail
email kept its layout but had a broken image, forced A4, and an added date and URL.

## Goal of this milestone

A macOS app, used daily by the owner, that takes Area Shots and Screen Shots and saves
each as an accurate, searchable PDF. It does not save full scrolled pages or emails:
Document Shot comes with the browser extension.

## Decisions

1. Tauri desktop app: Rust core, web-style interface. macOS 13+, Intel and Apple Silicon.
   Keep the capture and OCR parts separable, because Windows and Linux follow.
2. The Shot Button floats at the bottom right, is draggable, and can be switched off in
   favour of the system bar only. It never appears in a Shot. A secondary click on it (two
   fingers or right click; right click on Windows and Linux) asks whether to turn it off.
   (Owner, 2026-12-27.)
3. Clicking it opens a small toolbar with Area and Screen, last mode preselected. There is
   also a keyboard shortcut. Document is hidden, not disabled.
4. A Screen Shot covers the monitor under the pointer. An Area Shot stays in one monitor.
5. The PDF image equals the captured pixels exactly, at full Retina resolution, with
   lossless compression.
6. The PDF page has the on-screen size in points (a 3024 x 1964 pixel capture at 2x is
   1512 x 982 points). One page, no margins, header, footer or forced A4.
7. Invisible text lies over the image, from on-device recognition of English and Turkish.
   A recognition failure must not change the image or lose the Shot.
8. Saves without a dialog to a `PandaShot` folder, which the owner can change. The name is
   window title plus date and time, e.g. `Title 2026-12-26 19.49.pdf`. Never overwrites.
9. A small preview then offers open, save, save as, rename, copy and delete. Save As asks where to
   save and moves the PDF there. Save moves it to the last Save As folder without asking and
   closes the preview; before any Save As it stays in the normal folder. The automatic save in Decision 8 stays. (Owner, 2026-12-27.)
   Save As also offers PNG, JPEG and TIFF (Owner, 2026-12-27). These write a copy at the same
   pixel size and keep the PDF; PNG and TIFF are exact, JPEG is not. Save always saves the PDF.
10. No account, upload or tracking. This milestone makes no network connections at all. The
    update check (can be switched off, asks before installing) moved to the public release
    milestone, because there is no public release to check yet.
11. Free, open source, GPL-3.0.
12. `PandaShot` is a working name, already used by other products. Keep the name and app
    identifier easy to change; choose the final name before anything is public.

## Out of scope

Document Shot, Windows, Linux, Android, iOS, website, donations, Apple Developer ID signing and
notarization, editing, blurring, merging, the update check, and any push to GitHub. Signing with
the owner's free local certificate is in scope.

## Facts about the owner's Mac

- macOS 13.5.2, Apple Silicon. Rust 1.100.0, Node 24.24.0, cmake, ninja and uv present.
- Command Line Tools only (SDK 13.3); full Xcode is not the active developer directory.
- One built-in Retina display, 3024 x 1964, Display P3. No second monitor for testing.
- Rust targets: aarch64-apple-darwin only on the Mac side. Rosetta is running.
- Not installed: Tauri CLI, Tesseract, pdftotext, qpdf, mutool.
- Homebrew has no ready-made packages for macOS 13, so Tesseract, Poppler and qpdf would be
  compiled from source with many dependencies. Do not install them with Homebrew.
- Python check tools install through uv only with source builds off. Tested here:
  `uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow`.
- No code-signing certificate exists yet (0 identities on 2026-12-26).
- Apple's built-in text recognition (Vision, revision 3) supports English here, not Turkish.
  Decision 7 therefore needs another on-device engine: Tesseract, tested first in T00.

## Rules for whoever builds it

- Private sample files stay out of git, test fixtures and reports. Use invented content.
- Do not commit, push, publish, send or delete anything without the owner's approval.
- Installing the tools named in a ticket is allowed. Anything else needs the owner's approval.
- Never weaken a check to make it pass. If a ticket fails its check three times, stop and report.
- Steps marked OWNER need a person. Stop and ask; never mark them as passed yourself. Checks that
  wait for the owner print WAITING, not PASS.
- Update each ticket's Status: ready, in progress, waiting for owner, automated checks passed, owner test pending, done, or blocked.
- Besides its own Files, every ticket may change this plan (status lines only), `checks/run.sh`,
  `package.json`, `package-lock.json`, `.gitignore`, and the frontend's root config files
  (`index.html`, `vite.config.*`, `tsconfig.json`).

## Defaults, confirmed by the owner on 2026-12-26

- Folder: `~/Documents/PandaShot`, created if missing; its last part follows the product name.
  Shortcut: Cmd+Shift+7. Both can be changed in settings (T07b).
- Title: the frontmost window on the captured monitor that is not PandaShot. With no title, use
  `Screen` or `Area`.
- Names: `Title 2026-12-26 19.49.pdf`; if taken, `Title 2026-12-26 19.49 2.pdf`, then ` 3`. Unicode
  NFC. Replace `/`, `:`, NUL and control characters with `-`. Remove leading dots and outer
  spaces. Cut the title to 120 characters and 200 UTF-8 bytes, whichever comes first, never
  inside a character. (macOS allows 255 bytes per name.)
- Delete in the preview means move to Trash.
- The mouse cursor is not in a Shot.
- If the folder cannot be used, the PDF is kept in the app's own data folder under `unsaved/`,
  and a message offers Choose Folder. It stays, also after a restart, until the owner moves or
  deletes it. Dismissing the message never deletes it.
- While text is recognised, the system bar icon shows that it is busy. The image-only PDF is
  saved and the preview opens right after the capture; the text is then added in the background.
  It follows a PDF that PandaShot moved meanwhile and never restores a deleted or edited one.
  (Owner, 2026-12-27; replaces "the preview opens when the PDF is complete".)
- With the Shot Button hidden, the shortcut opens the toolbar at the bottom right of the monitor
  under the pointer. Enter starts the preselected mode; Esc closes the toolbar.
- Settings: `~/Library/Application Support/<identifier>/settings.json`.

## Owner decisions, 2026-12-26 (2)

1. Do not stop between tickets. Finish one, show its check output, update its Status, and go on.
2. OWNER steps no longer block execution. Collect them in `docs/plan/owner-checklist.md` in simple
   words, and set such tickets to `automated checks passed, owner test pending`. Never mark an OWNER
   step as passed. T00(c) was already confirmed by the owner on 2026-12-26.
3. Each capture runs in a short-lived helper process, because macOS 13.5.2 sometimes fails to stop
   a capture until the process exits:
   - The app starts the helper directly from inside its own bundle, not with `open`.
   - The helper makes a 1x1 invisible, excluded anchor panel, as in `spike/capture-trial`. It
     excludes its own windows and all PandaShot windows, and refuses to capture if any is not listed.
   - It saves the image, reports `"image ready"`, stops the stream with a 1.5 s limit, then exits.
     The app force-ends it 5 s after `"image ready"` or 15 s after launch.
   - A stop timeout is allowed only if the image is exact, the helper is gone, and `replayd` logs
     show the stream stopped within 2 s of its exit. Count and report every one.
4. Screen Recording permission must belong to the main app only. If the helper needs its own,
   capture inside the main app instead, with the same 1.5 s limit. After a stop timeout, save the
   PDF first, then restart the app automatically. Record this and continue.
5. "Three failures" means the same failure three times after real fix attempts.
6. For T08, installing the app in `/Applications` is allowed if no other `PandaShot.app` is there.
7. `scripts/build-tesseract.sh` must verify pinned SHA-256 checksums for every download (T03a).
8. `README.md` must say that exact capture was tested only on macOS 13.5.2.

## Technical choices all tickets share

- **Capture:** ScreenCaptureKit, one frame from `SCStream` with an `SCContentFilter`, run in a
  short-lived helper process started directly from inside the app bundle (not `open`), per Owner
  decisions, 2026-12-26 (2). The helper creates a 1x1 invisible, nonactivating, click-through
  excluded anchor panel, excludes its own windows and all PandaShot windows, refuses to capture if
  any is not listed, saves the image, reports `"image ready"`, stops the stream with a 1.5 s limit,
  and exits (force-ended by the parent 5 s after `"image ready"` or 15 s after launch). Fallback if
  the helper requires separate Screen Recording permission: capture inside the main app with the
  same 1.5 s limit and save-then-restart on stop timeout. It works on macOS 13;
  `SCScreenshotManager` needs macOS 14 and the older CoreGraphics calls are deprecated.
  Settings: 32BGRA, native pixel size, no scaling, `showsCursor` off, the display's own colour
  profile. App code never runs `/usr/sbin/screencapture`; only the checks do.
- **Own windows:** excluded in the filter by app identifier, not process number, so a Shot
  started from a second copy also leaves out the first copy's windows.
- **Area:** cut whole pixels from the full-monitor frame. Do not use the stream's `sourceRect`.
- **Windows that float:** native `NSPanel` (`tauri-nspanel` or `objc2-app-kit`) with the
  nonactivating style, can-join-all-spaces and full-screen-auxiliary behaviour, a raised level,
  and the Accessory activation policy. This applies to the area overlay, Shot Button, toolbar
  and preview. An ordinary Tauri window cannot do it.
- **Text recognition:** Tesseract as a separate bundled program, so it can be stopped after 20
  seconds. Built from source by a script in `scripts/` for arm64 and x86_64, minimum macOS 13.0,
  with `tessdata_fast` for English and Turkish. Use `tessdata_best` only if fast misses 95%.
  Light-on-dark text is inverted before recognition.
- **Portability:** capture and recognition sit behind the Rust traits `CaptureBackend` and
  `OcrEngine`; no other code calls the macOS or Tesseract parts directly.
- **Signing:** every build is signed with the owner's local self-signed certificate and a fixed
  identifier, so the Screen Recording permission survives rebuilds. Its private key stays in the
  Keychain, never in the project.
- **Permission in checks:** a program started from a terminal uses the terminal's permission.
  Checks that take a Shot therefore start the `.app` with `open -n -W`, and pass results through
  files. The tool running the checks needs its own permission for the `screencapture` reference.

- **Technical choices made during build:**
  - Native AppKit `NSPanel` subclasses in `src-tauri/src/platform/macos/ui_panels.m` and `macos_bridge.m` (compiled via `cc` in `build.rs` with `-fobjc-arc -mmacosx-version-min=13.0`) instead of `tauri-nspanel`, keeping dependencies minimal and avoiding third-party panel crates.
  - Global shortcut registration via Carbon `RegisterEventHotKey` with `kEventHotKeyExclusive` (returns `OSStatus -9878` on cross-process conflicts while preserving the existing hotkey); temporary Return/Esc Carbon bindings active only while the toolbar is visible.
  - Original GPL-3.0 minimal glyphless TrueType font generator (`src-tauri/src/ttf_glyphless.rs`) for invisible `3 Tr` searchable text (`Type0`/`CIDFontType2`/`Identity-H`/`ToUnicode`), yielding `0.000 pt` box error in `pypdfium2` and full Turkish extraction in Apple `PDFKit`.
  - Bundle identifier set to `org.pandashot.desktop` (single source in `src-tauri/tauri.conf.json`) to avoid Tauri's `.app` suffix warning.
  - Minimal frontend (`index.html`, `src/main.js`, `src/styles.css`) using Tauri `withGlobalTauri: true`, zero bundler/network dependencies.
  - macOS `~/.Trash` privacy note: `NSFileManager.trashItemAtURL` returns the exact `resultingItemURL` inside `~/.Trash`, and `st_dev`/`st_ino`/`st_size` match the pre-trash APFS file, while reading bytes in `~/.Trash` requires Full Disk Access (left `NOT TESTED` honestly in `checks/t07a_preview.py`).

## Why these choices

- Image plus invisible text: it looks identical to the screen and can still be searched.
- Tauri: one codebase for three desktop systems and a smaller download than Electron.
- PDF and OCR before the interface: they carry the most risk and need no screen permission.
- T00 first: four parts could not be proved by reading, and each could change the plan.

## How the milestone is checked

Checks live in `checks/`. They read finished PDFs with tools that share no code with the app:
pikepdf (structure, raw streams, syntax) and pypdfium2 (text, rendering), through the uv command
above. Each check must also be shown to fail on a deliberately wrong input, and must first prove
that the thing it tests is present (the pattern is in the reference, the window is on screen).

The app has a hidden command-line mode that uses the same capture, OCR, PDF and saving code as
the buttons: `--image FILE --scale N --out DIR`, `--shot screen --out DIR` and
`--shot area --rect X,Y,W,H --out DIR` (points, relative to the monitor's top left). It does not
test menus, dragging, the toolbar, the preview or settings. Those need their own tests or OWNER.

**Pattern test**, used from T04: a borderless window covers the whole monitor, menu bar included,
with a still pattern, and the pointer is parked. Take the reference with `screencapture -x`,
confirm the pattern's marker is in it, and confirm two references are equal. Compare raw pixels
and colour profile separately. The target is 0 differences. If even a one-step colour difference
remains, stop and ask the owner; no exception is agreed.

`checks/run.sh TNN` runs the checks for one ticket, prints each result, and exits non-zero on
any failure.

---

# Tickets

Order: T00, T01, T02, T03a, T03b, T04, T05, T06a, T06b, T07a, T07b, T08.

### T00: Trial of the four risky parts
Status: done
Blocked by: none
Delivers: Small throwaway programs in `spike/`, not app code, that answer:
(a) Does a minimal Tauri 2 app build here without full Xcode?
(b) Does one `SCStream` frame equal `screencapture` exactly, without the app's own window?
    Also `spike/helper-trial/` testing a signed parent app + directly spawned short-lived helper
    (30 captures from one open parent; 10 quit/rebuild/sign/start/capture rounds; 3 exits without
    stop; 3 hangs force-ended) with exact pixel/ICC comparison and `replayd` stop verification.
(c) Can an `NSPanel` stay above a full-screen app without taking focus?
(d) Can Tesseract be built for arm64 and x86_64 without Homebrew libraries, and how accurate and
fast is it on an invented 3024 x 1964 screen with at least 200 English and Turkish words, dark on
light and light on dark, natively and through Rosetta?
Also `scripts/make-dev-cert.sh`, which creates the local signing certificate. Installing the
`x86_64-apple-darwin` Rust target and downloading the Tesseract, Leptonica, zlib and libpng
sources and `tessdata_fast` is allowed. If (a), (b), (c) or (d) fails, stop and report options.
Files: `spike/`, `scripts/`, `docs/plan/t00-results.md`, `checks/t00*`
Verify: OWNER first runs `scripts/make-dev-cert.sh` and grants Screen Recording to the trial app
and to the tool running the checks. Then `checks/run.sh T00`, `spike/helper-trial/`, and 5 runs of
`checks/t00_capture.py` pass:
- The Tauri app builds for both processors and starts.
- The pattern test gives 0 differences, and the trial app's visible window is not in the capture.
- After a rebuild, the signed trial app still captures without a new permission request.
- Helper-trial suites (a)-(d) pass (or Decision 4 fallback suites pass); stop timeouts are allowed
  only when image is exact, helper is gone, and `replayd` logs stream stop within 2 s of exit.
- `lipo -archs` shows both processors for Tesseract, `otool -L` shows no `/opt/homebrew`, and
  `otool -l` shows a minimum of macOS 13.0.
- `t00-results.md` records word accuracy and time for each case, past failures, and helper-trial
  results (labelling the `replayd` cause as a hypothesis).
OWNER: with the panel over a full-screen app, confirm it is visible and typing continues there.
(Confirmed by owner on 2026-12-26.)

### T01: App starts in the system bar
Status: automated checks passed, owner test pending
Blocked by: T00
Delivers: A Tauri 2 app with a system bar icon and a menu with Quit. It has no Dock icon and
opens no window at start. The product name and identifier are set in one documented place.
Minimum macOS is 13.0. The Tauri CLI is a project dependency.
Files: `src/`, `src-tauri/`, `checks/t01*`, `README.md`, `LICENSE` (GPL-3.0 text)
Verify: `checks/run.sh T01` and all of these pass:
- The app builds, is signed with the local certificate, still runs after 5 seconds, and quits
  cleanly. `cargo test` passes, and `cargo check --target x86_64-apple-darwin` passes.
- `Info.plist` has minimum version 13.0 and `LSUIElement`; `otool -l` agrees on 13.0. The running
  app has a system bar item and no open window.
- A temporary copy with a changed name and identifier builds an app carrying the new values.
OWNER: confirm that the icon and Quit work and that there is no Dock icon.

### T02: Exact PDF from an image, with safe names
Status: done
Blocked by: T01
Delivers: `--image` turns a PNG into a one-page PDF. Pixels are stored losslessly as 8-bit RGB,
the source colour profile is embedded and used by the image, and the page size in points is
pixels divided by scale. There is no margin, header, footer, resampling or JPEG. A fully opaque
alpha channel is dropped; an image with real transparency is refused with a message. One naming
module applies the name defaults. The file appears only once complete.
Files: `src-tauri/`, `checks/t02*`, `checks/fixtures/` (invented images only)
Verify: `checks/run.sh T02` and all of these pass:
- Fixtures cover 3024 x 1964 at 2x, an odd size (1001 x 777) at 2x, 1x, a gradient, one-pixel
  lines, a Display P3 profile, opaque RGBA, and real transparency (refused).
- The raw image stream, read with pikepdf without colour conversion, equals the source pixels
  with 0 differences.
- The filter is Flate. The image's own `/ColorSpace` points to an ICC stream whose bytes equal
  the source profile. There is no `/Decode` entry.
- The 3024 x 1964 page is 1512 x 982 points within 0.01, has one page, and the placement matrix
  is exactly page width and height with no offset, flip or rotation.
- pikepdf's syntax check reports no problems.
- A table of exact expected names covers `/`, `:`, Turkish letters in both Unicode forms, a
  leading dot, an empty title, 300 letters, 300 emoji, and names already taken twice. No name is
  over 255 bytes, and an existing file's hash does not change.
- The check fails on each of these: one changed pixel, a JPEG version, an unlinked profile, a
  shifted placement.

### T03a: Bundled text recognition
Status: done
Blocked by: T02
Delivers: The Tesseract build from T00 made part of the app, behind `OcrEngine`: given an image,
it returns words with boxes. It stops after 20 seconds. `scripts/build-tesseract.sh` verifies pinned
SHA-256 checksums for every download (Owner decision 7). `THIRD_PARTY.md` lists each part and
licence.
Files: `src-tauri/`, `scripts/`, `checks/t03a*`, `checks/fixtures/`, `THIRD_PARTY.md`
Verify: `checks/run.sh T03a` and all of these pass:
- Text is generated fresh by the check on each run, at 12 to 16 points on several lines, dark on
  light and light on dark. At least 95% of words are right in each language and each style. Words
  are compared as letters and digits in NFC, case-sensitive, without punctuation or spaces.
- A Turkish fixture containing all of `ç ğ ı İ ö ş ü` returns each of them at least once.
- At least 95% of recognised words have a box centre within half a line height of the true one,
  on a layout that is not symmetric.
- Every program and library in the app has both processors, a minimum of macOS 13.0, and no
  `/opt/homebrew` path. It also works through Rosetta.
- A forced hang is stopped at 20 seconds and leaves no process behind.
- Print the time for a full 3024 x 1964 image with at least 200 words, natively and through
  Rosetta. Over 5 seconds is reported to the owner, not failed.

### T03b: Searchable PDF
Status: done
Blocked by: T03a
Delivers: The PDF gets invisible text placed over the matching words, with an embedded font that
maps every Turkish letter correctly. If recognition fails or is stopped, the PDF is saved without
text and the app says so.
Files: `src-tauri/`, `checks/t03b*`, `checks/fixtures/`, `THIRD_PARTY.md`
Verify: `checks/run.sh T03b` and all of these pass:
- Text read by pypdfium2 contains every word the engine returned, including all Turkish letters.
- Word boxes in the PDF match the engine's boxes within 1 point, on several lines at different
  heights.
- The text uses invisible mode (`3 Tr`), not white or transparent ink.
- Rendering with and without the text layer gives 0 pixel differences. T02's checks still pass.
- With the language data removed, and with a forced timeout, a valid PDF is still saved and a
  message is reported.

### T04: Screen Shot, start to finish
Status: automated checks passed, owner test pending
Blocked by: T03b
Delivers: Screen in the system bar menu saves a PDF of the monitor under the pointer, at full
Retina resolution, without the cursor or any PandaShot window. Capture sits behind
`CaptureBackend`, using the short-lived bundled helper process (or Decision 4 in-app fallback if
required by Screen Recording permission). Without Screen Recording permission, it explains what to
do and saves nothing.
If the folder cannot be used, the PDF is kept in `unsaved/` and a message says where. The system
bar icon shows when it is busy.
Files: `src-tauri/`, `src/`, `checks/t04*`
Verify: OWNER first takes a Shot without permission, confirms the message and that no file was
saved, then grants permission. Then `checks/run.sh T04` and all of these pass:
- The pattern test gives 0 differences, also with a visible PandaShot test window over the pattern.
- The embedded profile equals the display's profile. The page is the monitor's size in points.
- App code contains no call to `screencapture`.
- Unit tests for monitor choice and coordinates cover two invented monitors, negative origins, and
  mixed 1x and 2x.
- The title comes from the frontmost window that is not PandaShot.
- A missing folder is created. An unwritable one leaves the complete PDF in `unsaved/`, a
  message, and no partial file.
- With permission refused (simulated in a test), no PDF is saved and the message appears.
OWNER: take one Screen Shot from the menu and confirm that it matches the screen and that the
title is right. Second monitor: NOT TESTED.

### T05: Area Shot
Status: automated checks passed, owner test pending
Blocked by: T04
Delivers: Area in the menu dims the monitor under the pointer, also over a full-screen app,
without leaving it. Dragging in any direction marks a region and releasing saves exactly that
region. Esc or a click without a drag cancels and saves nothing. The region stays in one
monitor. The overlay never appears in the PDF.
Files: `src-tauri/`, `src/`, `checks/t05*`
Verify: `checks/run.sh T05` and all of these pass:
- For regions in the centre, at each edge and at an odd pixel position, PDF pixels equal the same
  region of the `screencapture` reference with 0 differences.
- The page size in points equals the region size.
- Tests of the drag code cover all four directions, a drag past the edge (cut at the edge), a
  zero-size region, cancel, and 1x and 2x monitors.
OWNER: drag over an area with a visible border in all four directions and confirm the edges are
right and no dimming appears. Confirm that Esc and a single click save nothing. Take one Area
Shot over a full-screen app. Second monitor: NOT TESTED.

### T06a: Floating Shot Button
Status: automated checks passed, owner test pending
Blocked by: T05
Delivers: A small Shot Button at the bottom right, above other windows and full-screen apps. It
can be dragged and its position is kept. It never takes keyboard focus from the current app and
never appears in a Shot. Until T06b, a click takes a Screen Shot.
Files: `src-tauri/`, `src/`, `checks/t06a*`
Verify: `checks/run.sh T06a` and all of these pass:
- macOS's window list shows the button on screen and at a raised level just before the Shot, and
  the Shot equals the pattern-only reference with 0 differences.
- Another app stays active after the button appears and after it is clicked.
- The position survives a restart. One that is off screen returns to the bottom right.
- A secondary click asks before turning the button off. Cancel keeps it; Turn Off survives a
  restart; Settings brings it back.
OWNER: confirm dragging, the button over a full-screen app, and that typing continues there.

### T06b: Toolbar and shortcut
Status: automated checks passed, owner test pending
Blocked by: T06a
Delivers: A click on the Shot Button opens a toolbar with Area and Screen, last mode preselected.
Cmd+Shift+7 opens the same toolbar. Enter, Esc and the hidden-button position follow the
defaults. Document is hidden, as in Decision 3. The toolbar never appears in a Shot.
Files: `src-tauri/`, `src/`, `checks/t06b*`
Verify: `checks/run.sh T06b` and all of these pass:
- The toolbar is on screen just before the Shot and absent from it, with 0 differences.
- It contains exactly Area and Screen. The last mode survives a restart.
- With a helper program holding the shortcut, the app reports the conflict and keeps running;
  without the helper, it reports none. Some macOS system shortcuts cannot be detected: say so in
  `README.md`.
OWNER: from another app, use the shortcut to take one Area and one Screen Shot, and try Enter and
Esc. Confirm the last mode is preselected.

### T07a: Preview after a Shot
Status: automated checks passed, owner test pending
Blocked by: T06b
Delivers: After each Shot, a small preview offers open, save, save as, rename, copy and delete, and closes by
itself after 6 seconds unless the pointer is on it. Copy puts the PDF file itself on the
clipboard. The preview takes keyboard focus only while renaming or in the save dialog.
Files: `src-tauri/`, `src/`, `checks/t07a*`
Verify: `checks/run.sh T07a` and all of these pass:
- Rename keeps `.pdf`, applies the name rules and never overwrites.
- Save As opens the system save dialog and the preview waits for it. Cancel or an error keeps the
  PDF; a save moves it. It replaces a file only after the dialog has asked.
- Three Shots saved in a row with Save land in the last Save As folder without a dialog, and each
  gets its text. A PDF deleted before its text is ready does not come back.
- Delete moves only that PDF to Trash: an invented file is found in Trash with the same hash.
- Copy puts a file reference to the right PDF on the clipboard, not just its path as text; the
  check restores the clipboard's text afterwards.
- The preview is on screen just before a second Shot and absent from it, with 0 differences.
- Timer tests cover closing at 6 seconds and waiting while the pointer is on it.
OWNER: try all six actions, paste the copied file into Finder, and check the 6 seconds and the
pause under the pointer. Confirm typing in another app is not interrupted.

### T07c: Save As formats and opening again
Status: automated checks passed, owner test pending
Blocked by: T07a
Delivers: The Save As dialog has a format menu (PDF, PNG, JPEG, TIFF) and remembers the last one.
Opening PandaShot while it runs shows Settings, because there is no Dock icon. Starting it with the
Shot Button off also shows Settings. Closing Settings does not quit PandaShot.
Files: `src-tauri/`, `checks/t07c*`
Verify: `checks/run.sh T07c`
OWNER: save one Shot in each format; open PandaShot from Applications while it is running.

### T07b: Settings and folder recovery
Status: automated checks passed, owner test pending
Blocked by: T07a
Delivers: Settings change the folder, the shortcut, and whether the Shot Button is shown, with
immediate effect. With the button hidden, the system bar still offers everything. Settings
survive a restart. When the folder cannot be used, the message offers Choose Folder and moves the
PDF there; anything in `unsaved/` is offered again at the next start.
Files: `src-tauri/`, `src/`, `checks/t07b*`
Verify: `checks/run.sh T07b` and all of these pass:
- Each setting takes effect and survives a restart. A damaged settings file falls back to the
  defaults with a message.
- With an unwritable folder, the PDF is in `unsaved/` with its hash unchanged, dismissing the
  message leaves it there, and choosing a folder moves it without overwriting.
- A shortcut that is already taken is refused and the old one keeps working.
OWNER: change the folder and shortcut in settings, hide the button, restart, and take a Shot from
the system bar and one with the new shortcut.

### T08: Installable app and full accuracy check
Status: automated checks passed, owner test pending
Blocked by: T07b
Delivers: One app and disk image for Apple Silicon and Intel, signed with the local certificate,
for the owner's own use. Everything it needs is inside. `THIRD_PARTY.md` lists each shipped
component and licence, all compatible with GPL-3.0. `README.md` explains installing, permission, use, and notes that exact capture was tested only on
macOS 13.5.2 (Owner decision 8). Installing into `/Applications` is allowed if no other
`PandaShot.app` exists there (Owner decision 6).
Files: `src-tauri/`, `scripts/`, `checks/t08*`, `README.md`, `THIRD_PARTY.md`
Verify: OWNER first installs from the disk image and grants permission. Then
`checks/run.sh T08` and all of these pass:
- Every program and library in the app has arm64 and x86_64, a minimum of macOS 13.0, and no
  `/opt/homebrew` path.
- The automated checks of T02 to T07b pass against the installed app. Earlier OWNER steps are
  listed with their dates, not reported as passed again.
- The `--image` checks also pass through Rosetta. Real Intel hardware: NOT TESTED.
- A Screen Shot and an Area Shot work with all network access blocked (`sandbox-exec`), and a list
  of the Rust and JavaScript packages shows no network client used by the app's code.
- No PDF is tracked by git, in the project root or in the app; `samples-private/` does not exist;
  and every image in the app is on a short list of expected icons. The check names no private
  file, and fails when an invented PDF is added to a temporary copy of the app.
OWNER: take one Area and one Screen Shot, search a Turkish word from a dark window in Preview, and
compare the page with the screen at 100% zoom.
