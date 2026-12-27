# Third-Party Components

`PandaShot` itself is licensed under the **GNU General Public License v3.0 (GPL-3.0)** (`LICENSE`).
Every component bundled with the app uses a GPL-3.0-compatible license.

## Bundled OCR Engine & Static Libraries

| Component | Version | License | GPL-3.0 Compatible | Source |
|---|---|---|:---:|---|
| Tesseract OCR | 5.5.0 | Apache-2.0 | Yes | https://github.com/tesseract-ocr/tesseract |
| tessdata_fast (`eng.traineddata`, `tur.traineddata`) | 4.1.0 | Apache-2.0 | Yes | https://github.com/tesseract-ocr/tessdata_fast |
| Leptonica | 1.85.0 | BSD-2-Clause | Yes | https://github.com/DanBloomberg/leptonica |
| libpng | 1.6.44 | PNG Reference Library License v2 (zlib-style) | Yes | https://github.com/pnggroup/libpng |
| zlib | 1.3.1 | zlib License | Yes | https://github.com/madler/zlib |

## Application Framework & Rust Crates

| Component | License | GPL-3.0 Compatible |
|---|:---:|:---:|
| Tauri 2 (`tauri`, `tauri-build`, `@tauri-apps/cli`) | Apache-2.0 / MIT | Yes |
| `cc` (build-time only) | Apache-2.0 / MIT | Yes |
| `flate2` | Apache-2.0 / MIT | Yes |
| `libc` | Apache-2.0 / MIT | Yes |
| `png` | Apache-2.0 / MIT | Yes |
| `serde`, `serde_json` | Apache-2.0 / MIT | Yes |
| `unicode-normalization` | Apache-2.0 / MIT | Yes |

## Invisible Searchable-PDF Font

`PandaShotInvisible` is generated directly by original GPL-3.0 Rust code in `src-tauri/src/ttf_glyphless.rs` with no third-party font file bundled.

## macOS System Frameworks & Libraries (Not Redistributed)

Linked dynamically from macOS: `libSystem.B.dylib`, `libc++.1.dylib`, `AppKit`, `Carbon`, `CoreGraphics`, `CoreMedia`, `CoreVideo`, `ImageIO`, `ScreenCaptureKit`, `UniformTypeIdentifiers`, `WebKit`.
