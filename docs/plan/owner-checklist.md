# PandaShot Mac Milestone — Owner Checklist

Tests to run in one sitting after automated checks finish.
No item below is marked passed by the agent unless explicitly confirmed by the owner.

## Already Confirmed by Owner

- **T00(c) (confirmed 2026-12-26):** The floating nonactivating panel stayed visible over a full-screen app while typing continued there.

- **T06a, position only (confirmed 2026-12-29):** The Shot Button stays in the same place after quitting and reopening.

## Tested by Claude on 2026-12-29 (not owner confirmation)

Done with a real mouse on the source of `9769f12`, before final packaging. The owner has not confirmed these.

- **T04:** the no-permission message.
- **T04 and T05:** one Screen Shot and one Area Shot; **Esc** closes without a Shot.
- **T06a and T06b:** dragging the button, its position after reopening, Turn Off and back, the toolbar, and full-screen Chrome.
- **T07a and T07c:** **Save**, and **Save As…** in PNG, JPEG and TIFF.
- **Fixes of 2026-12-27:** the button at the top of the screen, and saving to a separate disk (a FAT disk image, not a real USB stick).
- **Not testable here:** a second monitor, a real Intel Mac, a real USB stick, macOS versions other than 13.5.2.

## Pending Owner Tests

Items in the list above are still open here until the owner confirms them.

### T01 — System bar app
- Open `PandaShot.app`. Confirm a small icon appears in the top macOS system bar, there is **no Dock icon**, and no window opens at start.
- Click the system bar icon and click **Quit**. Confirm the icon disappears and the app closes cleanly.

### T04 — Screen Shot
- **No-permission test:** In System Settings → Privacy & Security → Screen Recording, temporarily switch **PandaShot** OFF, take a Screen Shot from the menu, and confirm it explains what to do and saves **no** file. Switch **PandaShot** back ON afterwards.
- With permission ON, click **Screen Shot** in the system bar menu. Confirm the saved PDF in `~/Documents/PandaShot` matches your screen and its filename uses the frontmost window's title.
- Note: Second monitor is **NOT TESTED** (only one display was available).

### T05 — Area Shot
- Click **Area Shot** in the system bar menu. Drag across a region with a visible border in all four directions (top-left→bottom-right, bottom-right→top-left, top-right→bottom-left, bottom-left→top-right). Confirm edges match and no dimming appears in the PDF.
- Start **Area Shot** again, press **Esc** (and once do a single click without dragging); confirm nothing is saved.
- Take one Area Shot over a full-screen app and confirm it stays on that Space.
- Note: Second monitor is **NOT TESTED**.

### T06a — Floating Shot Button
- Drag the floating **Shot Button** to a new spot, quit and reopen `PandaShot`, and confirm it stays there.
- Two-finger click the button. Confirm **Cancel** keeps it and **Turn Off** hides it, then bring it back in **Settings...**.
- Enter a full-screen app, confirm the button stays visible above it, and confirm typing continues uninterrupted there.

### T06b — Toolbar and shortcut
- From another app, press **Cmd+Shift+7**. Confirm the compact toolbar shows only **Area** and **Screen**, with your last mode preselected.
- Press **Enter** to start the preselected mode, and try **Esc** to close the toolbar without taking a Shot. Take one Area Shot and one Screen Shot via the shortcut and confirm the last mode stays preselected.

### T07a — Preview after a Shot
- After a Shot, test all six buttons: **Open**, **Save As…** (pick another folder and confirm the PDF moves there and the preview closes; macOS does not let a test press Save in this dialog), **Save** (on the next Shot, confirm it goes to that same folder without asking), **Rename** (confirm `.pdf` is kept and typing works), **Copy** (paste into Finder to confirm the PDF file itself is copied), and **Delete** (confirm the PDF moves to Trash; note: automated check verified exact Trash path, inode, device, and byte size because macOS blocks reading `~/.Trash` contents without Full Disk Access).
- Confirm the preview closes by itself after 6 seconds, pauses while the pointer hovers over it, and does not interrupt typing in another app (except while renaming).
- Note: You may empty the invented test PDFs (`PandaShot-T07a-Safe-Name 2.pdf` and `Safe-Name 2.pdf`) from your Trash.

### T07c — Save As formats and opening again
- After a Shot, click **Save As…** and pick **PNG**, **JPEG** and **TIFF** in the **Format** menu. Confirm the preview closes after each save, each copy opens and the PDF is still in its folder.
- With PandaShot running, open it again from Applications. Confirm **Settings** appears. Close it and confirm the system bar icon stays.

### Fixes of 2026-12-27
- Drag the **Shot Button** to the top of the screen and click it. Confirm the toolbar opens below it, fully visible.
- Open the toolbar, then click in another app. Confirm the toolbar closes.
- If you have a USB stick, use **Save As…** to it once, then **Save** on the next Shot. Confirm both PDFs are there.

### T07b — Settings and folder recovery
- Open **Settings...** from the system bar menu. Change the save folder and shortcut, uncheck **Show floating Shot Button**, quit and reopen `PandaShot`.
- Confirm all three settings persisted, take one Shot from the system bar menu, and take one Shot using your new shortcut (toolbar should open at the bottom right).

### T08 — Installed app check (`/Applications/PandaShot.app`)
- Open `/Applications/PandaShot.app` (installed from `dist-release/PandaShot.dmg`). Take one **Area Shot** and one **Screen Shot**.
- From a dark window containing Turkish text, search a Turkish word inside the saved PDF in **Preview**.
- Compare the saved PDF against the screen at **100% zoom**.
- Note: **Second monitor: NOT TESTED** | **Real Intel hardware: NOT TESTED** (Intel slice checked under Rosetta 2).
