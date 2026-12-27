# Code review, 2026-12-27 (Claude, whole Mac app)

Read: all of `lib.rs`, `shot.rs`, `naming.rs`, `settings.rs`, `ui_panels.m`, `macos_bridge.m`,
`CaptureHelper.swift`, `pdf_writer.rs`, `tesseract.rs`, `capture/macos.rs`, `main.js`. Not read in
full: `cli.rs`, `ttf_glyphless.rs`, `capture/area.rs`, `hotkey.rs`. Claude wrote part of this code,
so an IMP review is still useful.

Fixed the same day, because the owner reported it: opening PandaShot while it already runs showed
nothing.

**All 10 fixed on 2026-12-27, approved by the owner.** Most serious first. Tests: unit tests, `T07c`,
and the disk test run on an exFAT image (`PANDASHOT_TEST_DIR=<folder> cargo test saves_moves`).
Not tried on a real device: 6 (no second monitor) and 4 (needs a click in the folder dialog); 7 has
no test of its own because it depends on timing. The toolbar (9) now closes after 15 seconds or a
click elsewhere.

| # | Where | Problem | Evidence |
|---|---|---|---|
| 1 | `lib.rs` `execute_shot_blocking` | A failed Shot (no Screen Recording permission, or any capture error) shows nothing on screen; the message is only in Settings. The T04 permission test will fail. | Code |
| 2 | `ui_panels.m` `doDelete` | If moving to Trash fails, the error is ignored and the preview closes, so the PDF looks deleted but is not. | Code |
| 3 | `naming.rs` | Save, and the automatic save, fail on exFAT disks (most USB sticks): they need hard links. The automatic save falls back to `unsaved/`. | Tested: errno 45 on an exFAT image |
| 4 | `main.js` recovery button | Cancel in the folder dialog still moves the PDFs in `unsaved/` to the current folder. | Code |
| 5 | `lib.rs` `open_toolbar_ui` | With the Shot Button near the top of the screen the toolbar opens off screen. With the button on a second monitor it opens on the main one. | Code |
| 6 | `shot.rs` `capture_and_save` | Area Shot picks the monitor again from the pointer after the drag. Released over a second monitor, it captures the wrong one. | Code; no second monitor here |
| 7 | `lib.rs` + `CaptureHelper.swift` | If the previous preview closes by itself just as a Shot starts, the helper waits 3 s for that window and refuses the Shot. Short time window. | Code |
| 8 | `naming.rs` `rename_pdf_safe` | Changing only upper and lower case (`foo` to `Foo`) gives `Foo 2.pdf`. | Tested: errno 17 |
| 9 | `ui_panels.m` toolbar | While the toolbar is open, Enter and Esc do not reach other apps, and it never closes by itself. | Code |
| 10 | `settings.rs` | A folder typed as `~/Name` in Settings is taken literally, so Shots go to `unsaved/`. | Code |
