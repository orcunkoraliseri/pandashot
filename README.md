# PandaShot

A macOS, Windows, and Android screenshot tool whose output is an accurate, searchable PDF instead of an image.
Licensed under the GNU General Public License v3.0 (`LICENSE`).

## Status & Platform Notes

- **macOS exact capture testing note:** Exact pixel and colour-profile capture was tested **only on macOS 13.5.2** (Apple Silicon, built-in Retina display). Real Intel hardware: NOT TESTED (Intel slice verified under Rosetta 2).
- **Windows exact capture testing note:** Exact pixel and colour-profile capture was tested **only on Windows 11 Build 26200** (64-bit, single 1920 × 1200 SDR display at 150% scaling). Targets Windows 10 (version 2004 / build 19041 or newer) and Windows 11, 64-bit.
- **Android testing note:** Automated checks (including Airplane Mode, zero permissions, exact lossless PDFs, Display P3 ICC, normal & scrolling screenshots, Area Shot crop, actions, EN/TR/FR switching, and `unsaved/` recovery) passed across Android 10 (API 29), Android 11 (API 30), and Android 15 (API 35) `arm64-v8a` emulators. Targets Android 10 (API 29) and newer (`targetSdk 35`). Real Android phone hand check: pending owner verification (`docs/plan/android-owner-checklist.md`). **`armeabi-v7a` 32-bit runtime, real-phone HEIC photos, Android tablets, and Huawei tablets (HarmonyOS / EMUI): NOT TESTED** on real hardware.
- **Second monitor:** NOT TESTED on real hardware (multi-monitor and mixed-scaling logic covered by unit tests).
- **HDR display:** NOT TESTED on real hardware.

## Product Name & Identifier (Single Place)

Both the product name and the bundle identifier are configured in **one place** per platform:

- Desktop: `src-tauri/tauri.conf.json` → `productName` (`"PandaShot"`) and `identifier` (`"org.pandashot.desktop"`).
- Android: `android/branding.properties` → `appName` (`PandaShot`), `applicationId` (`org.pandashot.android`), and `folderName` (`PandaShot`).

`src-tauri/build.rs` and `src-tauri/build-signed.sh` read the desktop values; `android/app/build.gradle.kts` reads `android/branding.properties`. Changing only those fields rebrands the built app.

## Build (macOS 13+, universal arm64 + x86_64)

```bash
./scripts/make-dev-cert.sh   # once, creates local "pdfShot Local Dev" certificate
./src-tauri/build-signed.sh  # builds and signs PandaShot.app
```

## Build (Windows 10 2004+ / Windows 11, 64-bit, no administrator rights needed)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-tesseract-windows.ps1 -StageIntoApp
powershell -ExecutionPolicy Bypass -File scripts\package-windows.ps1
```

This produces `dist-release/PandaShot-Setup.exe` (per-user installer, no admin required) and `dist-release/PandaShot-Windows-Portable.zip`.

## Build (Android 10+ / API 29+, `arm64-v8a` and `armeabi-v7a`)

```bash
./scripts/package-android.sh
```

This creates a local signing keystore outside git (if missing), compiles the shared Rust PDF core and pinned Tesseract 5.5.0 JNI libraries with 16 KB ELF alignment, and produces `dist-release/PandaShot-Android.apk` (direct download, zero Google Play Services, zero internet permission) plus Play-ready `dist-release/PandaShot-Android.aab`.

## Install

### macOS (Disk Image)

1. Open `dist-release/PandaShot.dmg` and drag **PandaShot.app** into **Applications**.
2. Launch `/Applications/PandaShot.app`.
3. On first Shot, grant Screen Recording access to `PandaShot.app` in **System Settings → Privacy & Security → Screen Recording**.

### Windows (Per-user Installer or Portable Zip)

1. Run `dist-release/PandaShot-Setup.exe` (asks for **English**, **Türkçe**, or **Français** at setup and installs for the current user with no administrator password needed; because the installer is currently unsigned, Windows SmartScreen will show a warning — choose **More info → Run anyway**), or unzip `dist-release/PandaShot-Windows-Portable.zip` and run `pandashot.exe`.
2. PandaShot starts in the Windows taskbar system tray in your chosen language with no main window.

### Android (Direct APK Download)

1. Copy or download `dist-release/PandaShot-Android.apk` onto your Android 10+ phone and tap it to install (allow installing from your browser or Files app once when Android asks).
2. Take any normal or scrolling phone screenshot and tap **Share → PandaShot**, or open PandaShot (or its Quick Settings tile) and tap **New Shot**.
3. PandaShot requires **zero runtime permissions** and has **no internet permission**. Exact searchable PDFs save automatically to `Documents/PandaShot` (`Download/PandaShot` on Android 10) (or a custom folder in Settings, with automatic `unsaved/` recovery).

## Usage

- **Languages:** **English**, **Türkçe**, and **Français** — chosen during Windows setup and switchable anytime in **Settings** across Windows setup, tray menu, Settings, and native Windows panels (also switchable in the Windows portable copy). On macOS, Settings and the menu bar support switching while native macOS panels currently remain in English until updated on a Mac. On-device searchable text recognition supports English, Turkish, and French (rebuild macOS tessdata with `scripts/build-tesseract.sh` when updating a Mac build).

- **System bar / tray icon:** **Area Shot**, **Screen Shot**, **Settings...**, **Quit**.
- **Floating Shot Button:** draggable bottom-right button; click to open the compact toolbar (**Area** / **Screen**, last mode preselected). Two-finger or right click it to turn it off.
- **Global shortcut:** **Cmd+Shift+7** on macOS, **Ctrl+Alt+7** on Windows (changeable in Settings). With the toolbar open, **Enter** starts the preselected mode and **Esc** closes it. Note: some system shortcuts are reserved by macOS or Windows, and a conflict with them cannot be detected automatically. If your shortcut does nothing, choose another one in Settings; on Turkish/French Windows keyboards, `AltGr` equals `Ctrl+Alt`.
- **Cmd+P / Ctrl+P in Chrome (test version):** saves the whole web page, also the part below the screen, as one searchable PDF. Open PandaShot once, then load the `extension/` folder in `chrome://extensions` (Developer mode, **Load unpacked**). Normal printing stays in the Chrome menu.
- **Output folder:** `~/Documents/PandaShot` on macOS and your real Windows `Documents\PandaShot` folder (including OneDrive-redirected Documents) by default (changeable in Settings). If the folder cannot be written, PDFs are kept safely in `~/Library/Application Support/org.pandashot.desktop/unsaved/` (macOS) or `%APPDATA%\org.pandashot.desktop\unsaved\` (Windows) until recovered.
- **Preview:** after each Shot, offers **Open**, **Save** (to the last Save As folder, without asking), **Save As…** (choose where to save, and the format: PDF moves the file; PNG, JPEG or TIFF saves a copy and keeps the PDF; the preview then closes), **Rename**, **Copy** (copies the PDF file itself), and **Delete** (moves to Trash / Recycle Bin); auto-closes after 6 seconds unless hovered or renaming.
