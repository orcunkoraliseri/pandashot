# Windows WT00 Trial Results

Date: 2026-12-28
Machine: Windows 11 Enterprise Build 26200 (64-bit), non-administrator user account (`IsAdmin = False`).
Display: Single SDR monitor, `1920 x 1200` physical pixels at `150%` DPI (`144` DPI, `1280 x 800` logical points), display profile `AICCP_V1_TPLCD_41C6_SDR.icm` (1,136 bytes).

## Summary

| Trial | Result | Measured outcome |
|---|---|---|
| WT00(a) Static Windows Tesseract 5.5.0 | PASS | Built with portable WinLibs MinGW-w64 (zero admin) from exact pinned macOS SHA-256 sources (`zlib 1.3.1`, `libpng 1.6.44`, `leptonica 1.85.0`, `tesseract 5.5.0`, `tessdata_fast 4.1.0` `eng`+`tur`). `objdump -p` shows 0 MinGW/third-party DLLs (only `KERNEL32.dll` and `api-ms-win-crt-*.dll`). |
| WT00(b) Tauri 2 + `windows` crate on `x86_64-pc-windows-gnu` | PASS | Release binary built cleanly with `CARGO_TARGET_DIR=%LOCALAPPDATA%\pandashot-target` (outside OneDrive). 28/28 Rust unit tests pass. |
| WT00(c) WGC exact pixels @ 150% DPI + ICC + `WDA_EXCLUDEFROMCAPTURE` | PASS | `1920x1200` (`1280.0x800.0 pt`), **0 pixel differences** vs independent Win32 `BitBlt` reference, exact 1,136-byte display ICC embedded, `stop_ms = 4.28 ms`. Visible topmost magenta test panel (`WDA_EXCLUDEFROMCAPTURE = 0x11`, uncloaked) produced **0 pixel differences** vs pattern-only reference. |
| WT00(d) Non-activating floating Shot Button | PASS | Topmost `WS_EX_NOACTIVATE` + `WDA_EXCLUDEFROMCAPTURE` button appeared without changing foreground PID. |

## Notes
- Second monitor: NOT TESTED (single-display PC; multi-monitor geometry covered by unit tests).
- HDR display: NOT TESTED (SDR panel on this PC).
