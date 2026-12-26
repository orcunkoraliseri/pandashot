# Mac milestone: plan

Status: decisions confirmed by the owner on 2026-12-26. Tickets not written yet.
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
   favour of the system bar only. It never appears in a Shot.
3. Clicking it opens a small toolbar with Area and Screen, last mode preselected. There is
   also a keyboard shortcut. Document is hidden, not disabled.
4. A Screen Shot covers the monitor under the pointer. An Area Shot stays in one monitor.
5. The PDF image equals the captured pixels exactly, at full Retina resolution, with
   lossless compression.
6. The PDF page has the on-screen size in points (a 3024 x 1964 pixel capture at 2x is
   1512 x 982 points). One page, no margins, header, footer or forced A4.
7. Invisible text lies over the image, from on-device recognition of English and Turkish.
   A recognition failure must not change the image or lose the Shot.
8. Saves without a dialog to a `pdfShot` folder, which the owner can change. The name is
   window title plus date and time, e.g. `Title 2026-12-26 19.49.pdf`. Never overwrites.
9. A small preview then offers open, rename, copy and delete.
10. No account, upload or tracking. The only network use is an update check that can be
    switched off and asks before installing.
11. Free, open source, GPL-3.0.
12. `pdfShot` is a working name, already used by other products. Keep the name and app
    identifier easy to change; choose the final name before anything is public.

## Out of scope

Document Shot, Windows, Linux, Android, iOS, website, donations, signing, editing,
blurring, merging, and any push to GitHub.

## Facts about the owner's Mac

- macOS 13.5.2, Apple Silicon. Rust 1.100.0, Node 24.24.0, Homebrew present.
- Command Line Tools only (SDK 13.3); full Xcode is not the active developer directory.
- Not installed: Tauri CLI, Tesseract, pdftotext, qpdf, mutool.
- macOS asks for Screen Recording permission before the first capture.
- Apple's built-in text recognition (Vision, revision 3) was queried on this Mac: English is
  supported, Turkish is not. Decision 7 therefore needs another on-device engine, at least
  for Turkish, such as a bundled Tesseract with its English and Turkish data.

## Rules for whoever builds it

- Private sample files stay out of git, test fixtures and reports. Use invented content.
- Do not commit, push, publish, send or delete anything without the owner's approval.
