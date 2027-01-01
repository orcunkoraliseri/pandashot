# PandaShot Android owner checklist

Only a person holding a real Android phone can pass these steps. Automated checks run on the
virtual Android phone on the Mac and never mark these items as passed. Tick each box only after
trying it yourself on your extra Android phone (and optionally your main Android phone).

## AT04 — Screen Shot (normal and scrolling)
- [ ] Take a normal Android screenshot (Power + Volume Down), tap **Share → PandaShot**, and confirm PandaShot saves a PDF in `Documents/PandaShot` (or `Download/PandaShot` on Android 10) without asking for any permissions.
- [ ] Take a long scrolling screenshot (using your phone's "Capture more" / scroll button), tap **Share → PandaShot**, and confirm the full scrolling page saves as one sharp searchable PDF.
- [ ] Open PandaShot directly, tap **New Shot**, pick an existing screenshot, and confirm it saves as a searchable PDF.
- [ ] Add the **PandaShot** Quick Settings tile in your top swipe-down panel, tap it, and confirm it opens the screenshot picker cleanly.

## AT05 — Area Shot (exact crop)
- [ ] Take a screenshot with a clear border, choose **Area Shot**, drag the crop handles around the border, and confirm the saved PDF has crisp edges with no dimming or blur.
- [ ] Open **Area Shot** and cancel without saving; confirm no new PDF is created.

## AT06 — Preview, Actions, and Recent Shots
- [ ] After a Shot, try **Open** (opens in your phone's PDF viewer), **Share** (sends the PDF file to another app), **Save As** (save one copy each as PDF, PNG, and JPEG), **Rename** (try renaming to a new name and confirm `.pdf` stays), and **Delete** (confirm the file moves to Trash on Android 11+ or asks clearly before deleting on Android 10).
- [ ] Open PandaShot later and confirm your saved PDFs appear in **Recent Shots** and open properly.

## AT07 — Languages, Settings, and Custom Folder
- [ ] Open **Settings** and switch between **English**, **Türkçe**, and **Français**; confirm all menus and buttons update immediately with no cut-off text.
- [ ] Take a dark-background screenshot with Turkish words (`ç ğ ı İ ö ş ü`) and open the PDF in a PDF viewer; confirm searching a Turkish word finds it cleanly and the image matches the screen.
- [ ] Switch to **Français**, take a screenshot with French accented words (`café`, `résumé`, `château`, `cœur`, `où`), and confirm searching those words works.
- [ ] Pick a custom save folder in **Settings**, take a Shot, and confirm it saves there.

## AT08 — Real Install, Offline Check, and Keystore Backup
- [ ] Transfer `dist-release/PandaShot-Android.apk` to your extra Android phone and install it directly (allow installing from your browser or Files app when Android asks once).
- [ ] Turn on **Airplane Mode** (no Wi-Fi, no mobile data), take a screenshot, share it to PandaShot, and confirm the searchable PDF is created and searchable completely offline.
- [ ] Back up the local Android signing keystore from your Mac to a safe offline place (never upload it to GitHub) so future Android updates can install smoothly over this version.

## AT09 — Share Shot Menu
- [ ] On a saved Shot with text, tap **Share**, switch between **PDF**, **PNG**, and **JPEG**, and confirm the preview filename updates its extension cleanly.
- [ ] Tap **Gmail** (or Email) and confirm the file attaches with a clean filename (no long duplicate dates or numeric ID) and prefilled subject line.
- [ ] Tap **Google Drive** and confirm it opens Drive ready to save the file.
- [ ] Tap **More apps…** and confirm the standard Android share sheet opens with the clean filename.
- [ ] Tap **Copy text** and paste into a note app; confirm the recognized words match the screenshot.
- [ ] Share a screenshot with text and open **Share** immediately while **Reading text offline…** is still showing; confirm the PDF hint says sharing will wait, then confirm the shared PDF is searchable.
- [ ] Save a blank image with no text; confirm it shows **No text found** both right after saving and after closing and reopening from **Recent Shots**.
- [ ] Turn the phone sideways (landscape) and try large text size in Android Display settings; confirm the **Share Shot** sheet scrolls so you can reach and tap **Copy text**.

## AT10 — Home-Screen Widget & Screenshots Folder Link
- [ ] Add the **PandaShot Quick Actions** widget from **Settings → Add Widget to Home Screen** (or by long-pressing your home screen → Widgets).
- [ ] Check the widget at **5×2** and **4×2** sizes in both portrait and landscape; confirm **Latest saved** and the Share icon are visible in portrait and no button label is cut off.
- [ ] Tap **Convert Latest** (or **Settings → Link Screenshots Folder**): confirm the dialog mentions both `Pictures/Screenshots` and `DCIM/Screenshots` (Samsung and Xiaomi) and opens in the right folder on your phone.
- [ ] Try linking an empty folder first and confirm PandaShot warns that no screenshots were found there yet.
- [ ] Link your real Screenshots folder, take a new screenshot, and tap **Convert Latest** once; confirm it converts cleanly into one searchable PDF.
- [ ] Tap **Convert Latest** a second time without taking a new screenshot; confirm it opens your existing saved Shot instead of creating a duplicate PDF.
- [ ] Tap **Latest saved** to open the Shot, and tap its Share icon to jump straight to the **Share Shot** sheet.
- [ ] Tap **Unlink** in **Settings** and confirm the folder is unlinked cleanly (no longer reads your Screenshots folder).

## Not tested on real hardware
- Android tablets (responsive phone layout tested on emulator only).
- Huawei tablets (HarmonyOS / EMUI — zero Google Play Services makes APK installation possible on APK-compatible models, but untested).
