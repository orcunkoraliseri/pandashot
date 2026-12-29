# PandaShot Windows owner checklist

Only a person sitting at the Windows PC can pass these steps. Automated checks never mark them as
passed. Tick each box only after trying it yourself.

> **2026-12-29:** the new automated check `WT11` passed with real mouse and keyboard over full-screen
> (F11) Chrome: Shot Button on top, typing, Ctrl+Alt+7, Enter, Esc, and Area Shot drags in all four
> directions. The boxes below stay open until the owner tries them.

> **2026-12-29:** the owner confirmed the idle tray icon looks fine on real dark and light
> taskbars. The busy icon is still to confirm.

> **2026-12-29:** the owner downloaded `PandaShot-Setup.exe` from https://pandashot.app; its SHA-256
> matches the tested installer. Installing that downloaded copy is NOT confirmed: the installed files
> are still from 2026-12-28 (same program).

> **2026-12-29, later:** the owner installed the new build (store add-on, 12 px button limit), which is now
> the public download. The full automated install and uninstall check (`WT08`) passed on it. The boxes below
> stay open until the owner tries them.

## WT01 — System tray start
- [ ] Start PandaShot and confirm the tray icon is clearly visible on BOTH a **light** and a **dark** Windows taskbar theme (idle icon, and busy icon while taking a Shot), no window opens, and no taskbar button appears.
- [ ] Open the tray menu and confirm **Quit** closes PandaShot cleanly.

## WT04 — Screen Shot
- [ ] Open a normal window with a clear title, then click **Screen Shot** in the tray menu.
- [ ] Confirm the saved PDF matches the screen at 100% zoom, has no mouse pointer or PandaShot UI in it, and uses that window's title.

## WT05 — Area Shot
- [ ] Click **Area Shot** and drag in all four directions over something with a crisp border; confirm the edges match and no dark dimming appears in the PDF.
- [ ] Confirm pressing **Esc** or clicking without dragging cancels and saves nothing.
- [ ] Open a browser in full-screen mode (F11) and take an Area Shot over it.

## WT06a — Floating Shot Button
- [ ] Drag the floating Shot Button to a new corner, restart PandaShot, and confirm it stays there.
- [ ] Open a browser or presentation in full-screen mode (F11) and confirm the Shot Button stays visible and typing still works there.
- [ ] Right-click the Shot Button, try **Cancel** (stays), then **Turn Off** (hides), then bring it back from **Settings**.

## WT06b — Toolbar and shortcut
- [ ] From another app, press **Ctrl+Alt+7**, confirm the compact toolbar opens with **Area** and **Screen** (last mode preselected), and test **Enter** and **Esc**.

## WT07a & WT07c — Preview and Save As formats
- [ ] After a Shot, test **Open**, **Save**, **Save As…** (in PDF, PNG, JPEG, and TIFF), **Rename** (also press **Esc** while renaming to confirm it cancels), **Copy** (paste the PDF file into File Explorer), and **Delete** (check the Recycle Bin; if you have a USB stick or network folder without a Recycle Bin, confirm Windows warns before permanently deleting).
- [ ] Confirm the preview closes after 6 seconds, pauses while the pointer hovers over the **Save** button, resumes closing after moving off the **Save** button, and does not steal typing focus unless renaming or in Save As.
- [ ] While PandaShot is already running, launch PandaShot again and confirm **Settings** opens; close **Settings** and confirm PandaShot stays running in the tray.

## WT07b — Settings and recovery
- [ ] Change the save folder and shortcut in Settings, hide the Shot Button, restart PandaShot, and take a Shot from the tray and with the new shortcut.

## WT08 — Real install & end-to-end check
- [ ] Run `dist-release/PandaShot-Setup.exe` (expect the unsigned Windows SmartScreen warning -> More info -> Run anyway) and confirm it asks you to choose **English**, **Türkçe**, or **Français** and installs without asking for an administrator password.
- [ ] Launch PandaShot right after installing and confirm the tray menu, toolbar, preview, and Settings open in the language you picked during installation.
- [ ] Take one Area Shot and one Screen Shot containing Turkish text on a dark background, open the PDF, and confirm searching a Turkish word works and the picture matches the screen.

## WT10 — Multi-language switching & French searchable PDF
- [ ] Open Settings, switch the language between **English**, **Türkçe**, and **Français**, and confirm the tray menu, toolbar, preview buttons, and Settings update immediately with no cut-off button text.
- [ ] With **Français** selected, take a Shot containing accented French text (such as `café`, `résumé`, `château`, `cœur`, `où`), open the PDF, and confirm searching those words works.

## WT09 — Chrome Ctrl+P (test version)
- [ ] Open `chrome://extensions`, enable Developer mode, click **Load unpacked**, and pick `extension/`.
- [ ] Press **Ctrl+P** on a long web page (such as a Gmail message or news article) and confirm PandaShot saves one searchable PDF and shows the preview.

## Not tested on real hardware
- Second monitor (covered by unit tests only).
- HDR display (not available on this PC).
