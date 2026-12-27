# PandaShot

A macOS screenshot tool whose output is an accurate, searchable PDF instead of an image.
Licensed under the GNU General Public License v3.0 (`LICENSE`).

## Status & Platform Notes

- **Exact capture testing note:** Exact pixel and colour-profile capture was tested **only on macOS 13.5.2** (Apple Silicon, built-in Retina display).
- **Second monitor:** NOT TESTED.
- **Real Intel hardware:** NOT TESTED (Intel slice verified under Rosetta 2).

## Product Name & Identifier (Single Place)

Both the product name and the bundle identifier are configured in **one place**:

- `src-tauri/tauri.conf.json` → `productName` (`"PandaShot"`) and `identifier` (`"org.pandashot.desktop"`).

`src-tauri/build.rs` reads those values at compile time and `src-tauri/build-signed.sh` reads them when signing the built `.app` bundle. Changing only those two fields rebrands the built app, its `Info.plist`, and its code-signing identifier.

## Build (macOS 13+, universal arm64 + x86_64)

```bash
./scripts/make-dev-cert.sh   # once, creates local "pdfShot Local Dev" certificate
./src-tauri/build-signed.sh  # builds and signs PandaShot.app
```

## Install from Disk Image

1. Open `dist-release/PandaShot.dmg` and drag **PandaShot.app** into **Applications**.
2. Launch `/Applications/PandaShot.app`.
3. On first Shot, grant Screen Recording access to `PandaShot.app` in **System Settings → Privacy & Security → Screen Recording**.

## Usage

- **System bar icon:** **Area Shot**, **Screen Shot**, **Settings...**, **Quit**.
- **Floating Shot Button:** draggable bottom-right button; click to open the compact toolbar (**Area** / **Screen**, last mode preselected). Two-finger or right click it to turn it off.
- **Global shortcut:** **Cmd+Shift+7** (changeable in Settings). With the toolbar open, **Enter** starts the preselected mode and **Esc** closes it. Note: some macOS system shortcuts are reserved by the OS and cannot be detected as conflicts automatically.
- **Cmd+P in Chrome (test version):** saves the whole web page, also the part below the screen, as one searchable PDF. Open PandaShot once, then load the `extension/` folder in `chrome://extensions` (Developer mode, **Load unpacked**). Normal printing stays in the Chrome menu.
- **Output folder:** `~/Documents/PandaShot` by default (changeable in Settings). If the folder cannot be written, PDFs are kept safely in `~/Library/Application Support/org.pandashot.desktop/unsaved/` until recovered.
- **Preview:** after each Shot, offers **Open**, **Save** (to the last Save As folder, without asking), **Save As…** (choose where to save, and the format: PDF moves the file; PNG, JPEG or TIFF saves a copy and keeps the PDF; the preview then closes), **Rename**, **Copy** (copies the PDF file itself), and **Delete** (moves to Trash); auto-closes after 6 seconds unless hovered or renaming.
