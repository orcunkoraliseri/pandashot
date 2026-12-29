# Device tests: do PandaShot files open correctly elsewhere?

PandaShot runs on the Mac and on Windows. These tests check its **files** on the owner's other devices.
They do not test an app there. The Windows app has its own list, `windows-owner-checklist.md`; no
Android, iPhone or iPad version exists yet.

**Test files:** `dist-release/device-test/`, made from an invented page (nothing private), as PDF,
PNG, JPEG and TIFF. Copy the folder to each device: USB stick for Windows, cable or your own cloud
drive for Android, AirDrop for iPad and iPhone.

Write PASS, FAIL (and what you saw) or NOT TESTED. Only the owner can fill this in.

| # | Test | Windows laptop | Android phone | iPad | iPhone (when it comes) |
|---|---|---|---|---|---|
| 1 | The PDF opens: one page, no white margin, nothing cut off | | | | |
| 2 | Zoomed in, the small text is sharp and the thin lines are separate | | | | |
| 3 | Searching the PDF for `accurate` finds it | | | | |
| 4 | Searching the PDF for `çalışma` finds it | | | | |
| 5 | A word can be selected and copied, and pastes correctly | | | | |
| 6 | The colour bars look the same as on the Mac (small screen differences are normal) | | | | |
| 7 | PNG and JPEG open | | | | |
| 8 | TIFF opens (many phones cannot show TIFF; that is not a PandaShot error) | | | | |
| 9 | The PDF can be sent by email or a chat app and still opens | | | | |

Open the PDF with:
- **Windows:** Microsoft Edge, then Adobe Reader if installed. Print preview should show one page.
- **Android:** the Files app or Google Drive, then Chrome. If search finds nothing in one app, try
  another before writing FAIL: some simple viewers have no search.
- **iPad and iPhone:** Files, then Books.

## App tests on each device

- **Windows:** the app exists since 2026-12-28. Its checks are in `windows-owner-checklist.md`.
- **Android, iPad, iPhone:** no app yet (see the roadmap). On iPhone and iPad
  a Shot starts from Share, because no floating button is allowed over other apps.
