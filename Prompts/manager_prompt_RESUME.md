# PandaShot Manager Prompt - session handover

**Last updated:** 2026-12-27. Edit in place; never fork copies. Keep it short: details belong in
the plan. Old log entries move to `Prompts/archive/` when the log passes about 15 entries.

> **START HERE (new session)**
>
> **What this is:** PandaShot (called pdfShot until 2026-12-27), a free, open-source screenshot tool whose output is
> an accurate PDF. Terms are in `GLOSSARY.md`.
>
> **Where we are:** the Mac app is built and installed at `/Applications/PandaShot.app` with the
> 2026-12-27 work: Save As in PDF, PNG, JPEG or TIFF, the preview closes after a successful Save
> As, Settings when it is opened again, and fixes for the 10 code review findings. All of it is
> committed and pushed to GitHub.
>
> **Repository:** `https://github.com/orcunkoraliseri/pandashot` (public). Everything is on `main`,
> with a cleaned history (no Gmail address): commit only with the GitHub noreply address. GitHub
> Pages publishes `main`, so the root `index.html` and `icon.svg` are the website; the app's own
> window is `src/settings.html`. The old private `pdfShot` repository was replaced by this one; its
> full history is in `dist-release/pdfShot-old-history.bundle` on the owner's Mac. Never publish it.
>
> **Done on 2026-12-27 evening:** panda icon, the rename to PandaShot everywhere
> (identifier `org.pandashot.desktop`; old settings are copied once at first start), Cmd+P in
> Chrome, the Ko-fi link on the website, `AGENTS.md`. Kept on purpose: the signing certificate
> name `pdfShot Local Dev`, `pdfShot_private_samples/`, the GitHub repository name, the archive.
>
> **Cmd+P in Chrome (test version):** `extension/` catches Cmd+P, captures the whole page through
> Chrome's debugger and sends it to the app (`src-tauri/src/page_host.rs`), which writes one
> searchable PDF and shows the preview. The app registers itself with Chrome at every start. Chrome
> lets no app install an extension silently: today it is loaded by hand as an unpacked extension.
> For new users it needs the Chrome Web Store; then the app can offer it at first start through
> Chrome's `External Extensions` folder and the user confirms once. Check:
> `node checks/webpage/run.mjs <app binary outside Desktop> <work folder> long.html inner.html`.
> Known limits: pages over 40,000 px are cut (with a warning), text in frames from other sites is
> not searchable, Google Docs keeps its own Cmd+P.
>
> Since 19:50 the page is saved with real text (Chrome's own PDF on one sheet), sharp at any zoom. The
> app compares it with the screen and saves a picture with double detail if anything moved (Stripe's
> marketing page does this). To see why a page is refused, make a folder `debug-pages` in the app's
> settings folder. Gmail was tried in the owner's Chrome and works.
>
> **Owner's order of work (2026-12-27):** 1 website live on GitHub Pages; 2 Ko-fi; 3 Stripe;
> 4 Coinbase; 5 commit and push the whole project; 6 the owner downloads it on a Windows PC, the
> Windows version is built and tested there; 7 the website offers both Mac and Windows.
>
> **Website:** https://orcunkoraliseri.github.io/pandashot/ (one screen, EN/TR/FR, owner approved). `RELEASED = false` in the page hides the download.
> The owner is buying `pandashot.app`. Still to check: trademark registers and the App Store.
> Then the owner tests below and `docs/plan/launch-plan.md` (draft, to discuss).

## Left to do on the Mac milestone

1. Owner: `docs/plan/owner-checklist.md`, then `docs/plan/device-tests.md` (files are ready in
   `dist-release/device-test/`). Only the owner can pass those steps.
2. `T04` and `T08` cannot pass from a terminal without Screen Recording permission: T04 needs the
   system `screencapture` tool to see the test window. Run both from Antigravity.
3. Optional IMP review: Claude reviewed the code (`docs/plan/code-review-2026-12-27.md`) but also
   wrote part of it.
4. Not testable here: a second monitor, a real Intel Mac, macOS versions other than 13.5.2.
5. `T03a` draws random pages and sometimes fails: over 120 Turkish pages 99.6% of words were right,
   but 2 pages had no `İ` (`İstanbul` read as `istanbul`). Not caused by the 2026-12-27 changes.

## Running the checks

- `checks/run.sh <ticket>`, one at a time: they share the screen. Quit the installed PandaShot first
  (its button would be in the pictures) and tell the owner to leave the Mac alone, because test
  dialogs open on screen. Reopen the app afterwards.
  Typing during T07c lands in its save dialog and fails the check.
- "Pattern markers missing in reference" with wallpaper colours means the terminal has no Screen
  Recording permission. Run the check from Antigravity, or use PandaShot itself for the reference:
  `PANDASHOT_APP=<built app> uv run --no-project --no-build --with pikepdf==8.15.1 --with
  pypdfium2==5.16.1 --with pillow python3 checks/selfref.py t07a_preview` (also
  `t06a_shot_button`, `t06b_toolbar_shortcut`, `t07b_settings_recovery`, `dialogs`).
- Build: `src-tauri/build-signed.sh`. If the compiler is killed (SIGKILL), run it again.
- `scripts/package-dmg.sh` refuses to replace the installed app. Move the old one away first.

## Decisions waiting for the owner

1. What comes after the Mac milestone: Windows and Linux are next in the roadmap.
2. Final product name, before anything is public.

## 1. Role

You are the project manager. You keep the plan correct, turn owner decisions into tickets, judge
IMP findings against the files, and prepare prompts. You do not build unless the owner asks.

Flow: Claude plans -> IMP checks the plan -> owner approves fixes -> Gemini builds with `/goal`
-> IMP checks the build -> owner approves fixes.

## 2. Files

| File | Holds |
|---|---|
| `docs/plan/mac-milestone.md` | The authority: decisions, rules, tickets, ticket status |
| `docs/plan/owner-checklist.md` | What the owner must try by hand |
| `docs/plan/t00-results.md` | Trial results and the macOS capture quirk |
| `GLOSSARY.md` | Agreed terms only |
| `Prompts/manager_prompt_RESUME.md` | This handover |
| `Prompts/archive/mac_milestone_imp_prompt.md` | IMP check of the plan (used 2026-12-26; describes the old T01 to T08) |
| `Prompts/archive/imp_review_mac_milestone_deepseek-v4.1-flash-1214_2026-12-26.md` | Second IMP review. The first was pasted in chat only |

If this file and the plan disagree, the plan wins. Fix this file.

## 3. Binding rules

- The owner's private samples were moved on 2026-12-26 to
  `~/Desktop/pdfShot_private_samples`, then back into this project at the owner's request, to
  `pdfShot_private_samples/`, which `.gitignore` excludes. Never remove that rule, and never commit, upload, describe in reports or use as test fixtures. Gemini and IMP must
  not open them.
- Commit or push only when the owner asks. The GitHub repo is
  public: check for private details before every push.
- "Done" needs the check output. OWNER steps can only be passed by the owner.
- Never weaken a check. Three failures on one ticket means stop and report.
- One tool edits the files at a time.

## 4. Roadmap

1. Mac milestone: Area Shot and Screen Shot (current).
2. Windows and Linux, update check, website with donations, public release.
3. Browser extension with Document Shot: full Gmail emails and YouTube pages. Test early on
   those two; Chrome's debugger permission shows a warning.
4. Android. 5. iOS, through Share, because iOS allows no floating button over other apps.

Website: one page, English and Turkish, GitHub Pages, donations by GitHub Sponsors or Ko-fi and
by crypto. Check first that payouts are supported in the owner's country.

Before anything is public: final name (`PdfShot` is on Google Play, `xcoo/pdfshot` on GitHub,
`ShotPDF` in the Chrome Web Store; trademarks were not searched), decide whether `Prompts/` is published, and check the email address in the commit history.

## 5. Prompts for Gemini

The full-build prompt was used and is finished. Write a new one only for new tickets, as one
complete prompt that runs to the end, with owner steps collected at the end: the owner does not
want many rounds between Claude and Gemini.

## 6. Session log (newest first)

- **2026-12-27 (end of day):** The owner found that the preview stayed open after Save As. Now every
  successful Save As closes it; a failed one keeps it open with the error. Unit tests 22/22 and
  T07c pass. T07a failed once (preview closed while the save dialog was open; cause not proven,
  probably real input during the check), then passed 3 of 3; it now reports the dialog state. The
  other GUI checks were not rerun on this build. The owner tried it and said it works. Name search
  finished (see above).
- **2026-12-27 (later):** Save As formats, opening again, 10 review fixes, `checks/t07c_formats.py`,
  device tests, website draft (`site/`, not published) and launch plan draft. 22 unit tests, T02,
  T03a, T03b, T05, T06a, T06b, T07a, T07b, T07c and the dialog check passed; T04 and T08 did not (above).
- **2026-12-27:** Gemini finished T00 to T08. Claude added Save, Save As, turn-off by secondary
  click and background text. 17 unit tests and the T02, T03b, T06a, T06b, T07a and T07b checks
  passed (T06a to T07b with `checks/selfref.py`). First push, to the private repo.
- **2026-12-26:** Two IMP reviews, both AMBER. Owner approved: T00 trial, splits of T03, T06 and
  T07, local signing certificate, no cursor, `unsaved/` folder, busy icon, and stop-and-ask on any
  pixel difference. Not taken from the reviews: Homebrew tools (replaced by Python tools), a
  message channel between app copies (exclusion by identifier instead), splitting T08.
- **2026-12-26:** Planning finished with the owner. Local git started (`d605f83`, first version
  of the plan). Tickets, IMP prompt and this handover written. Apple's text recognition was
  tested on the Mac: English yes, Turkish no. Update check moved to the public release. Owner confirmed the
  defaults (folder, shortcut, Trash) and has no second monitor.
