# IMP Review: PandaShot - Windows milestone

**Model / date:** `claude-opus-5-6` | 2026-12-28 | read-only

**Bottom line:** Not ready to release yet. One rare fault can silently delete a saved Shot.

## Verdict: AMBER

The base is solid: the release files match their documented fingerprints, and `index.html` is unchanged. Fix findings 1 to 7 before the real install test and before touching `main`.

I changed no project files. I did run the already built app and Chrome on invented pages in a temporary folder. I did not rerun the project's own checks.

## Findings

**1. [P0] A saved Shot can be lost while its text is being added**
- **Where:** `src-tauri/src/naming.rs:440` and `:471-493`
- **Problem:** For Windows error 1176 with no backup name, [Microsoft says](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew) the original file no longer exists. The app treats this as "the user deleted it", then deletes the new copy too, with no warning. I found this by reading; I did not trigger it.
- **Fix:** Give `ReplaceFileW` a backup name. Restore the backup on error 1177, and delete spare copies only once the final PDF exists.
- **Verify:** Simulate errors 1175, 1176 and 1177. One complete PDF must always remain.

**2. [P1] Delete can be permanent without a warning**
- **Where:** `src-tauri/src/platform/windows/ui_panels.rs:2840-2860`
- **Problem:** The [permanent-delete warning flag](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-shfileopstructw) is missing, so a drive without a Recycle Bin may lose the file while the app reports it as recycled. Network paths are also turned into invalid `UNC\server\...` paths.
- **Fix:** Add `FOF_WANTNUKEWARNING`, drop the flags that would hide it, and map `\\?\UNC\` to `\\`.
- **Verify:** Delete from a local disk, a USB stick and a network folder.

**3. [P1] Chrome pages lose their sharp text version**
- **Where:** `src-tauri/src/page_host.rs:355-373`, `src-tauri/src/platform/windows/page_check.rs:18` and `:697-730`
- **Problem:** The app refused all 9 invented pages I sent it directly, plus a one-colour PDF it had made itself. It reported 100% difference, but Windows drew the two pages I compared with 0% difference. The cause is not found.
- **Second fault:** Words are matched only near the start of their line. Long paragraphs scored 0.056 against a required 0.85, and the added search text does not rescue them because line 366 reuses the old score.
- **Effect:** By the code, Chrome then saves a searchable picture instead.
- **Fix:** Log which drawing step fails and fix it. Track each word's position, and use the new score after adding search text.
- **Verify:** Long paragraphs must return a saved path from `text-pdf`, not `refused`.

**4. [P1] The installer has no licence texts**
- **Where:** `src-tauri/tauri.windows.conf.json:3-17`, `scripts/package-windows.ps1:55-57`
- **Problem:** Only the zip gets `LICENSE` and `THIRD_PARTY.md`. The generated installer script has an empty licence setting and lists neither file.
- **Fix:** Bundle both files. Add the full third-party notices, including the compiler runtime and the remaining Rust packages.
- **Verify:** Install silently and check both files exist. Add this to WT08.

**5. [P1] Mac text recognition can stop working after this merge**
- **Where:** `src-tauri/src/ocr/tesseract.rs:244-248`, `src-tauri/build-signed.sh:33`
- **Problem:** French data is now required on Mac too, but the Mac build does not check for it. With older prepared files, every Shot would lose searchable text.
- **Fix:** Require only the languages in use, and stop the Mac build if a file is missing.
- **Verify:** Rebuild the Mac data, then run T03a, T03b and T08 on a Mac.

**6. [P1] The tray icon is black on transparent**
- **Where:** `src-tauri/src/lib.rs:60-61` and `:1481-1482`
- **Problem:** Every solid pixel is pure black, so the icon nearly disappears on a dark taskbar. This PC uses the light theme, which hides the problem.
- **Fix:** Use a Windows icon that is visible on both themes.
- **Verify:** Look at the idle and busy icons in both themes.

**7. [P1] The preview may stay open forever**
- **Where:** `src-tauri/src/platform/windows/ui_panels.rs:1926-1971`
- **Problem:** Moving onto a button uses up the single "mouse left" message. Leaving from that button sends no other message, so the 6-second timer stays paused. This comes from the code, not a live test.
- **Fix:** While hovered, check the pointer position on a short timer.
- **Verify:** Move a real mouse onto Save, then quickly off the window.

**8. [P2] Windows can be mis-sized across screens**
- **Where:** `src-tauri/src/platform/windows/ui_panels.rs:1170-1178`, `:1236-1318`, `:1475-1606`
- **Problem:** Fonts and button positions keep the first screen's scaling, and scaling changes are not handled.
- **Fix:** Handle `WM_DPICHANGED` and redo the layout each time a window is shown.
- **Verify:** Use two screens at 100% and 150%.

**9. [P2] Translation is incomplete**
- **Where:** `src-tauri/src/shot.rs:97-99`, `:121-123`, `:224-228`; `src-tauri/src/settings.rs:92`, `:200-208`; `src-tauri/src/capture/mod.rs:53-71`; `src-tauri/src/platform/mod.rs:245`
- **Problem:** Many warnings stay in English. Native Mac panels also stay English, although `README.md` says the languages are available on Mac.
- **Fix:** Move the messages into `i18n.rs`. Translate the Mac panels or correct the README.
- **Verify:** Trigger each error in Turkish and French.

**10. [P2] Some failures are hidden**
- **Where:** `src-tauri/src/platform/windows/ui_panels.rs:1656-1677`, `:2140-2145`; `src-tauri/src/lib.rs:857`
- **Problem:** A failed Copy or Rename shows nothing. Esc does not cancel a rename.
- **Fix:** Show a note on failure, and make Esc restore the old name.
- **Verify:** Lock the clipboard, then the PDF, and try each action.

**11. [P2] Uninstall leftovers, and a check that touches the real install**
- **Where:** `src-tauri/nsis/hooks.nsh:20-22`, `checks/win_t08_release.py:120` and `:182-184`
- **Problem:** Uninstall leaves the Chrome connection entry behind. WT08 uses the normal per-user install entries, so it can disturb a real PandaShot install.
- **Fix:** Remove the Chrome entry only if it belongs to this install. Make WT08 stop if PandaShot is already installed.
- **Verify:** Compare the registry before and after.

**12. [P2] Some checks can pass when a feature is broken**
- **Where:** `checks/win_t09_webpage.py:46-65`, `checks/win_t07a_preview.py:49-54`, `checks/win_t10_i18n.py:77-108`
- **Problem:** WT09 accepts the picture fallback. WT07a fakes the mouse hover. WT10 compares labels but not whether they fit.
- **Fix:** Require the real-text version, use real mouse movement, and measure label widths.
- **Verify:** Break each feature on purpose; its check must fail.

## Answers to the 12 questions

1. **Capture:** I found no exactness fault on one normal screen, and the topmost test pattern does not hide a bug. A size mismatch only prints a note (`src-tauri/src/capture/windows.rs:361-365`); see 8.
2. **Windows and focus:** I found no re-entrancy crash, but each dialog leaks one font (`ui_panels.rs:2519`, `:2644`). The folder picker is not excluded from Shots, and exclusion failures are ignored (`:130-134`, `:2782-2794`).
3. **Files:** Reserved names, trailing dots, case-only renames and redirected Documents are handled in the code. The replace step is not safe; see 1.
4. **Text recognition:** Keep the current order. In a small test, French-first read 65 of 65 French words against 63 at one size, and Turkish was identical; downloads are fingerprint-checked, and the hidden window and 20-second stop look correct. See 5 for Mac.
5. **Installer language:** The codes and handoff are correct. On an upgrade, the saved language wins over the installer choice; the portable copy starts in English.
6. **Translations:** Not complete; see 9 and 12. "Enregistrer sous…" and long error messages are the main clipping risks, not visually confirmed.
7. **Licences:** The listed licences look compatible, and I found no unexpected bundled library. The notices are incomplete; see 4.
8. **Chrome:** Registration and messaging work in the code and in my direct test. The page check does not; see 3.
9. **Mac:** Most shared changes are separated by system. The French data is the main risk; see 5 and 9.
10. **False passes:** Yes, mainly WT09, WT07a and WT10; see 12.
11. **Privacy:** I found no network code in the app. The installer may download Microsoft's web component if it is missing; see 2 for Delete.
12. **Release blockers:** Findings 1 to 7, then the owner's install test and a Mac rebuild.

## Not verified

- Windows 10, a second screen, HDR, and 100%, 125% or 200% scaling.
- A Mac build or any Mac check.
- The project's reported test passes.
- The interactive installer and its SmartScreen warning.
- A full Ctrl+P run inside Chrome.

## Fix Handoff Prompt

```text
You are fixing PandaShot on branch windows-milestone. Read AGENTS.md and
Prompts/manager_prompt_RESUME.md first.
Do not commit, push, or touch main or index.html. Never weaken a check.
Do not open private sample files.

Fix in this order, adding a failing test first where possible:
1. naming.rs swap_into_place / replace_pdf_if_unchanged: pass a backup name to
   ReplaceFileW. Handle 1175, 1176 and 1177 so one complete PDF always remains.
   Never delete the temp file while the final PDF is missing because of a failed
   replace. Still never restore a PDF the user deleted.
2. ui_panels.rs trash_file_impl: add FOF_WANTNUKEWARNING, let the warning show,
   and map \\?\UNC\ to \\.
3. page_check.rs / page_host.rs: the release exe reports "different 1.000" even for
   its own one-colour PDF with a matching view. Log each step of
   render_pdf_page_winrt, find the cause and fix it. Then track per-word positions
   in words_in_place, and use the new score after the search layer is added.
   Keep the 0.20 and 0.85 limits.
4. Put LICENSE, THIRD_PARTY.md and full third-party notices in the NSIS install.
   Assert them in WT08.
5. tesseract.rs: require only the languages in lang_spec. Make the Mac build stop
   if a traineddata file is missing. Update T03a.
6. Add Windows tray icons visible on light and dark taskbars.
7. Preview hover: poll the pointer while hovered so leaving from a child button
   restarts the 6 s timer.
Then the P2 items:
8. WM_DPICHANGED and re-layout on show.
9. Move the remaining English messages to i18n.rs. Translate the Mac panels or
   correct README.md.
10. Show Copy and Rename failures. Esc cancels a rename.
11. Uninstall removes only our own Chrome host key. WT08 stops if PandaShot is
    already installed.
12. WT09 must fail on picture fallback. WT07a uses real mouse movement. WT10 checks
    label widths in EN/TR/FR.
Also free the dialog fonts at ui_panels.rs:2519 and :2644.

Run cargo test and WT01-WT10. Rebuild both release files and record new SHA-256
values. Report every failed or skipped check. Leave Mac checks marked NOT RUN
until they are run on a Mac.
```

**Next step:** Give the handoff prompt to the assistant doing the fixes, and wait with your install test until the files are rebuilt.
