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

## Not tested on real hardware
- Android tablets (responsive phone layout tested on emulator only).
- Huawei tablets (HarmonyOS / EMUI — zero Google Play Services makes APK installation possible on APK-compatible models, but untested).
