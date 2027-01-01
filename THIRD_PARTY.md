# Third-Party Components and Notices

`PandaShot` itself is licensed under the **GNU General Public License v3.0 (`LICENSE`)**.
Every component bundled with the application (macOS `.app`/`.dmg`, Windows NSIS installer, and Windows portable zip) uses a GPL-3.0-compatible license.

---

## 1. Bundled OCR Engine & Static Native Libraries

| Component | Version | License | GPL-3.0 Compatible | Source |
|---|---|---|:---:|---|
| Tesseract OCR | 5.5.0 | Apache-2.0 | Yes | https://github.com/tesseract-ocr/tesseract |
| tessdata_fast (`eng.traineddata`, `tur.traineddata`, `fra.traineddata`) | 4.1.0 | Apache-2.0 | Yes | https://github.com/tesseract-ocr/tessdata_fast |
| Leptonica | 1.85.0 | BSD-2-Clause | Yes | https://github.com/DanBloomberg/leptonica |
| libpng | 1.6.44 | PNG Reference Library License v2 (zlib-style) | Yes | https://github.com/pnggroup/libpng |
| zlib | 1.3.1 | zlib License | Yes | https://github.com/madler/zlib |

---

## 2. Bundled Windows Runtime Loader & Static Compiler Runtime (Windows GNU Builds)

| Component | License | GPL-3.0 Compatible | Source |
|---|---|:---:|---|
| `WebView2Loader.dll` (Microsoft Edge WebView2 SDK) | BSD-3-Clause | Yes | https://github.com/MicrosoftEdge/WebView2Feedback |
| GCC C/C++ Runtime (`libgcc`, `libstdc++`, `libwinpthread`, statically linked into Windows GNU binaries) | GPL-3.0 with GCC Runtime Library Exception v3.1 / MIT-style (`winpthreads`) | Yes | https://gcc.gnu.org/ / https://www.mingw-w64.org/ |
| MinGW-w64 CRT Runtime (statically linked into Windows GNU binaries) | ZPL-2.1 / MIT / Public Domain | Yes | https://www.mingw-w64.org/ |

---

## 3. Application Framework & Rust Crates

### Direct Rust Dependencies (`src-tauri/Cargo.toml`)

| Component | License | GPL-3.0 Compatible |
|---|:---:|:---:|
| `base64` | MIT / Apache-2.0 | Yes |
| `cc` (build-time only) | MIT / Apache-2.0 | Yes |
| `flate2` | MIT / Apache-2.0 | Yes |
| `libc` | MIT / Apache-2.0 | Yes |
| `png` | MIT / Apache-2.0 | Yes |
| `serde`, `serde_json` | MIT / Apache-2.0 | Yes |
| `tauri`, `tauri-build`, `@tauri-apps/cli` | Apache-2.0 / MIT | Yes |
| `unicode-normalization` | (MIT OR Apache-2.0) AND Unicode-3.0 | Yes |
| `windows`, `windows-core` (Windows target) | MIT / Apache-2.0 | Yes |

### Transitive Rust Crate Inventory (Windows `x86_64-pc-windows-gnu`, `src-tauri/Cargo.lock`)

All transitive crates resolved for Windows builds are verified GPL-3.0 compatible:

- **MIT OR Apache-2.0 / Apache-2.0 OR MIT / Apache-2.0 / MIT:** `anyhow`, `autocfg`, `base64`, `bit-set`, `bit-vec`, `bitflags`, `block-buffer`, `bytes`, `camino`, `cargo-platform`, `cargo_metadata`, `cargo_toml`, `cc`, `cfb`, `cfg-if`, `const-oid`, `cookie`, `cpufeatures`, `crc32fast`, `crossbeam-channel`, `crossbeam-utils`, `crypto-common`, `ctor`, `darling`, `darling_core`, `darling_macro`, `deranged`, `derive_more`, `derive_more-impl`, `digest`, `dirs`, `dirs-sys`, `displaydoc`, `dom_query`, `dpi`, `dtoa`, `dyn-clone`, `embed-resource`, `equivalent`, `erased-serde`, `fastrand`, `fdeflate`, `find-msvc-tools`, `flate2`, `fnv`, `form_urlencoded`, `getrandom`, `glob`, `hashbrown`, `heck`, `html5ever`, `http`, `hybrid-array`, `ico`, `ident_case`, `idna`, `idna_adapter`, `image`, `indexmap`, `infer`, `itoa`, `json-patch`, `jsonptr`, `keyboard-types`, `libc`, `lock_api`, `log`, `markup5ever`, `mime`, `mio`, `muda`, `new_debug_unreachable`, `num-conv`, `num-traits`, `parking_lot`, `parking_lot_core`, `percent-encoding`, `phf`, `phf_codegen`, `phf_generator`, `phf_macros`, `phf_shared`, `pin-project-lite`, `plist`, `png`, `powerfmt`, `precomputed-hash`, `proc-macro2`, `quick-xml`, `quote`, `regex`, `regex-automata`, `regex-syntax`, `rustc-hash`, `rustc_version`, `schemars`, `schemars_derive`, `scopeguard`, `semver`, `serde`, `serde-untagged`, `serde_core`, `serde_derive`, `serde_derive_internals`, `serde_json`, `serde_repr`, `serde_spanned`, `serde_with`, `serde_with_macros`, `serialize-to-javascript`, `serialize-to-javascript-impl`, `servo_arc`, `sha2`, `shlex`, `simd-adler32`, `siphasher`, `smallvec`, `socket2`, `stable_deref_trait`, `string_cache`, `string_cache_codegen`, `strsim`, `syn`, `synstructure`, `tao`, `tauri`, `tauri-build`, `tauri-codegen`, `tauri-macros`, `tauri-runtime`, `tauri-runtime-wry`, `tauri-utils`, `tauri-winres`, `tendril`, `thiserror`, `thiserror-impl`, `time`, `time-core`, `time-macros`, `tokio`, `toml`, `toml_datetime`, `toml_parser`, `toml_writer`, `tray-icon`, `typeid`, `typenum`, `unicode-segmentation`, `url`, `urlpattern`, `utf8_iter`, `utf_types`, `uuid`, `version_check`, `web-time`, `web_atoms`, `webview2-com`, `webview2-com-macros`, `webview2-com-sys`, `window-vibrancy`, `windows`, `windows-collections`, `windows-core`, `windows-future`, `windows-implement`, `windows-interface`, `windows-link`, `windows-numerics`, `windows-result`, `windows-strings`, `windows-sys`, `windows-targets`, `windows-threading`, `windows-version`, `windows_x86_64_gnu`, `winnow`, `wry`, `zmij`.
- **BSD-3-Clause / BSD-3-Clause AND MIT / BSD-3-Clause OR Apache-2.0:** `alloc-no-stdlib`, `alloc-stdlib`, `brotli`, `brotli-decompressor`, `moxcms`, `pxfm`.
- **MPL-2.0:** `cssparser`, `cssparser-macros`, `dtoa-short`, `option-ext`, `selectors`.
- **Unicode-3.0 / (MIT OR Apache-2.0) AND Unicode-3.0:** `icu_collections`, `icu_locale_core`, `icu_normalizer`, `icu_normalizer_data`, `icu_properties`, `icu_properties_data`, `icu_provider`, `litemap`, `potential_utf`, `tinystr`, `unicode-ident`, `unicode-normalization`, `writeable`, `yoke`, `yoke-derive`, `zerofrom`, `zerofrom-derive`, `zerotrie`, `zerovec`, `zerovec-derive`.
- **Zlib / Zlib OR Apache-2.0 OR MIT:** `bytemuck`, `foldhash`, `miniz_oxide`, `raw-window-handle`, `static_vcruntime`, `tinyvec`, `zlib-rs`.
- **0BSD / CC0-1.0 / Unlicense OR MIT:** `adler2`, `aho-corasick`, `byteorder`, `byteorder-lite`, `dunce`, `memchr`, `same-file`, `walkdir`, `winapi-util`.

---

## 4. Invisible Searchable-PDF Font

`PandaShotInvisible` is generated directly by original GPL-3.0 Rust code in `src-tauri/src/ttf_glyphless.rs` with no third-party font file bundled.

---

## 5. System Libraries (Not Redistributed)

- **macOS:** Linked dynamically from macOS: `libSystem.B.dylib`, `libc++.1.dylib`, `AppKit`, `Carbon`, `CoreGraphics`, `CoreMedia`, `CoreVideo`, `ImageIO`, `ScreenCaptureKit`, `UniformTypeIdentifiers`, `WebKit`.
- **Windows:** Linked dynamically from Windows 10/11: `KERNEL32.dll`, `USER32.dll`, `GDI32.dll`, `SHELL32.dll`, `OLE32.dll`, `ADVAPI32.dll`, `D3D11.dll`, `DXGI.dll`, `WINDOWSCODECS.dll`, `mscms.dll`, `SHCORE.dll`, `COMDLG32.dll`, `api-ms-win-crt-*.dll`, and WinRT `Windows.Graphics.Capture` and `Windows.Data.Pdf`.

---

## 6. Third-Party License Texts & Notices

### Apache License, Version 2.0 (Tesseract OCR, tessdata_fast, Tauri, and Apache-2.0 Rust crates)

> Copyright The Tesseract OCR Contributors, Tauri Programme within The Commons Conservancy, and respective crate authors.
>
> Licensed under the Apache License, Version 2.0 (the "License"); you may not use these files except in compliance with the License. You may obtain a copy of the License at:
>
> http://www.apache.org/licenses/LICENSE-2.0
>
> Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the specific language governing permissions and limitations under the License.

### BSD-2-Clause License (Leptonica 1.85.0)

> Copyright (C) 2001-2024 Leptonica. All rights reserved.
>
> Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
> 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL ANY CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

### BSD-3-Clause License (`WebView2Loader.dll` / Microsoft Edge WebView2 SDK, and BSD-3-Clause Rust crates)

> Copyright (C) Microsoft Corporation and respective contributors. All rights reserved.
>
> Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
> 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
> 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

### PNG Reference Library License v2 (libpng 1.6.44)

> Copyright (c) 1995-2024 The PNG Reference Library Authors.
>
> The PNG Reference Library is supplied "AS IS". The Contributing Authors and Group 42, Inc. disclaim all warranties, expressed or implied, including, without limitation, the warranties of merchantability and of fitness for any purpose. The Contributing Authors and Group 42, Inc. assume no liability for direct, indirect, incidental, special, exemplary, or consequential damages, which may result from the use of the PNG Reference Library, even if advised of the possibility of such damage.
>
> Permission is hereby granted to use, copy, modify, and distribute this source code, or portions hereof, for any purpose, without fee, subject to the following restrictions:
> 1. The origin of this source code must not be misrepresented.
> 2. Altered versions must be plainly marked as such and must not be misrepresented as being the original source.
> 3. This Copyright notice may not be removed or altered from any source or altered source distribution.

### zlib License (zlib 1.3.1 and zlib-licensed Rust crates)

> Copyright (C) 1995-2024 Jean-loup Gailly and Mark Adler.
>
> This software is provided 'as-is', without any express or implied warranty. In no event will the authors be held liable for any damages arising from the use of this software.
>
> Permission is granted to anyone to use this software for any purpose, including commercial applications, and to alter it and redistribute it freely, subject to the following restrictions:
> 1. The origin of this software must not be misrepresented; you must not claim that you wrote the original software. If you use this software in a product, an acknowledgment in the product documentation would be appreciated but is not required.
> 2. Altered source versions must be plainly marked as such, and must not be misrepresented as being the original software.
> 3. This notice may not be removed or altered from any source distribution.

### MIT License (MIT-licensed Rust crates and `winpthreads`)

> Copyright (c) the respective crate and runtime authors.
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

### GCC Runtime Library Exception v3.1 & MinGW-w64 Runtime Notice (Windows GNU Builds)

> Windows GNU executables (`pandashot.exe` and `tesseract.exe`) statically link GCC runtime libraries (`libgcc`, `libstdc++`, governed by the GNU General Public License v3.0 with GCC Runtime Library Exception, Version 3.1: https://www.gnu.org/licenses/gcc-exception-3.1.html) and the MinGW-w64 runtime (`mingw-w64-crt` and `winpthreads`, Copyright (c) 2009-2024 mingw-w64 project, licensed under ZPL-2.1, MIT, and public domain terms).

### Mozilla Public License 2.0 & Unicode License v3 (Transitive Rust Crates)

> Transitive crates licensed under MPL-2.0 (`cssparser`, `cssparser-macros`, `dtoa-short`, `option-ext`, `selectors`) are governed by https://www.mozilla.org/en-US/MPL/2.0/. Transitive Unicode/ICU crates (`icu_*`, `unicode-normalization`, `unicode-ident`, `litemap`, `tinystr`, `writeable`, `yoke`, `zerofrom`, `zerotrie`, `zerovec`, etc.) are governed by Unicode-3.0 (https://www.unicode.org/license.txt).

## Android components

All Android libraries bundled in PandaShot for Android are open-source and compatible with GPL-3.0-only, with zero proprietary Google Play Services or analytics dependencies.

| Component | Version / Source | License | Role |
|---|---|---|---|
| **Tesseract OCR**, **Leptonica**, **libpng**, **zlib**, **tessdata_fast** (`eng`, `tur`, `fra`) | Same pinned versions and SHA-256 checksums listed above (`scripts/build-tesseract-android.sh`) | Apache-2.0 / BSD-2-Clause / libpng / Zlib | Cross-compiled via Android NDK (`arm64-v8a`, `armeabi-v7a`) and statically linked into `libpandashot_ocr.so` |
| **Android NDK `cpu-features`** | Bundled with Android NDK `27.2.12479018` | BSD-2-Clause | Runtime CPU feature detection for Tesseract on Android |
| **Kotlin Standard Library** | `2.0.21` | Apache-2.0 | Android app language runtime |
| **AndroidX Core, AppCompat, Activity Compose, ExifInterface** | `core-ktx 1.15.0`, `appcompat 1.7.0`, `activity-compose 1.9.3`, `exifinterface 1.3.7` | Apache-2.0 | Android UI, per-app locale, EXIF orientation, and system pickers |
| **Jetpack Compose & Material 3** | BOM `2024.12.01` | Apache-2.0 | Declarative Android user interface |
| **`jni` Rust crate** (plus `pandashot-core` crates listed above) | `0.21` | MIT OR Apache-2.0 | Rust-to-Kotlin JNI bridge for `libpandashot_core.so` |
