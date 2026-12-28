"""WT00: Trial of risky Windows parts (static Tesseract, WGC 0-diff @ 150% DPI, WDA exclusion, non-activating button)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import pikepdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402


def compare_exact(pdf_path: Path, ref_img, ref_icc: bytes, scale: float) -> str:
    with pikepdf.open(pdf_path) as pdf:
        problems = pdf.check()
        if problems:
            raise RuntimeError(f"pikepdf problems: {problems}")
        if len(pdf.pages) != 1:
            raise RuntimeError(f"Expected 1 page, got {len(pdf.pages)}")
        page = pdf.pages[0]
        mb = [float(v) for v in page.MediaBox]
        exp_w = ref_img.width / scale
        exp_h = ref_img.height / scale
        if abs((mb[2] - mb[0]) - exp_w) > 0.01 or abs((mb[3] - mb[1]) - exp_h) > 0.01:
            raise RuntimeError(f"MediaBox mismatch: got={mb}, exp=[0,0,{exp_w},{exp_h}]")
        im = page.Resources.XObject["/Im0"]
        if im.get("/Filter") != pikepdf.Name("/FlateDecode"):
            raise RuntimeError(f"Unexpected filter: {im.get('/Filter')}")
        cs = im.get("/ColorSpace")
        if ref_icc:
            if not (isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased")):
                raise RuntimeError(f"Expected /ICCBased ColorSpace, got {cs}")
            pdf_icc = bytes(cs[1].read_bytes())
            if pdf_icc != ref_icc:
                raise RuntimeError(f"ICC mismatch: pdf={len(pdf_icc)}B vs ref={len(ref_icc)}B")
        raw_px = bytes(im.read_bytes())
        ref_px = ref_img.tobytes()
        if raw_px != ref_px:
            diffs = 0
            max_step = 0
            first = None
            for i in range(0, min(len(raw_px), len(ref_px)), 3):
                if raw_px[i : i + 3] != ref_px[i : i + 3]:
                    diffs += 1
                    step = max(
                        abs(raw_px[i] - ref_px[i]),
                        abs(raw_px[i + 1] - ref_px[i + 1]),
                        abs(raw_px[i + 2] - ref_px[i + 2]),
                    )
                    if step > max_step:
                        max_step = step
                    if first is None:
                        y, x = divmod(i // 3, ref_img.width)
                        first = (x, y, tuple(raw_px[i : i + 3]), tuple(ref_px[i : i + 3]))
            raise RuntimeError(f"Pixel mismatch: diffs={diffs}, max_step={max_step}, first={first}")
    return f"{ref_img.width}x{ref_img.height} ({exp_w:.1f}x{exp_h:.1f}pt), 0 pixel diffs, ICC={len(ref_icc)}B"


def main() -> int:
    print("=== WT00: Windows risky-parts trial ===")
    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Built pandashot.exe not found: {exe}")

    phys_w, phys_h, scale = wc.get_primary_monitor_metrics()
    print(f"Display metrics: {phys_w}x{phys_h} @ {scale*100:.0f}% DPI (scale={scale})")

    with tempfile.TemporaryDirectory(prefix="pandashot_wt00_") as tmp_name:
        tmp = Path(tmp_name)
        cfg = tmp / "cfg"

        # 1. Exact WGC vs independent Win32 BitBlt on 150%-scaled full-screen pattern window.
        with wc.pattern_window(tmp) as pinfo:
            ref1, ref_icc, ref_scale = wc.capture_bitblt_reference()
            wc.verify_pattern_markers(ref1, ref_scale)
            ref2, _, _ = wc.capture_bitblt_reference()
            if ref1.tobytes() != ref2.tobytes():
                raise RuntimeError("Two consecutive BitBlt references differed!")

            out1 = tmp / "plain"
            st1 = tmp / "st1.json"
            subprocess.run(
                [
                    str(exe),
                    "--shot",
                    "screen",
                    "--out",
                    str(out1),
                    "--config-dir",
                    str(cfg),
                    "--status-file",
                    str(st1),
                ],
                check=True,
                timeout=45,
            )
            data1 = json.loads(st1.read_text(encoding="utf-8"))
            msg1 = compare_exact(Path(data1["pdf_path"]), ref1, ref_icc, ref_scale)
            print(f"WT00 WGC exact capture PASS: {msg1}, stop_ms={data1.get('stop_ms'):.2f}")

            # 2. Visible excluded test window (WDA_EXCLUDEFROMCAPTURE) must be visible on screen
            #    and absent from WGC capture with 0 diffs.
            out2 = tmp / "excl"
            st2 = tmp / "st2.json"
            ready2 = tmp / "win_ready.json"
            proceed2 = tmp / "proceed.flag"
            proc = subprocess.Popen(
                [
                    str(exe),
                    "--shot",
                    "screen",
                    "--out",
                    str(out2),
                    "--config-dir",
                    str(cfg),
                    "--status-file",
                    str(st2),
                    "--test-visible-window",
                    "--window-ready",
                    str(ready2),
                    "--proceed-file",
                    str(proceed2),
                ]
            )
            if not wc.wait_for_file(ready2, timeout=10.0):
                proc.terminate()
                raise RuntimeError("Test panel did not appear")
            wid = int(wc.read_json_retry(ready2)["window_id"])
            winfo = wc.get_window_info(wid)
            proceed2.write_text("go\n", encoding="utf-8")
            proc.wait(timeout=45)
            if not (winfo["visible"] and not winfo["cloaked"] and winfo["topmost"] and winfo["affinity"] == 0x11):
                raise RuntimeError(f"Test panel window attributes wrong: {winfo}")
            data2 = json.loads(st2.read_text(encoding="utf-8"))
            msg2 = compare_exact(Path(data2["pdf_path"]), ref1, ref_icc, ref_scale)
            print(f"WT00 WDA_EXCLUDEFROMCAPTURE PASS (hwnd=0x{wid:x}, affinity=0x11): {msg2}")

        # 3. Non-activating floating Shot Button leaves foreground window active.
        with wc.titled_window(tmp, "WT00ForegroundApp") as tw:
            fg_before = wc.get_foreground_pid()
            client = wc.AppClient(exe, cfg / "gui", tmp / "ctl")
            client.start()
            try:
                ui = wc.wait_ui(client, "shot_button_visible", True)
                btn_info = wc.get_window_info(int(ui["shot_button_window_id"]))
                if not (btn_info["visible"] and btn_info["topmost"] and btn_info["affinity"] == 0x11):
                    raise RuntimeError(f"Shot button window attributes wrong: {btn_info}")
                fg_after = wc.get_foreground_pid()
                if fg_after != fg_before:
                    raise RuntimeError(f"Shot button stole focus: before={fg_before}, after={fg_after}")
                print(f"WT00 non-activating Shot Button PASS (fg_pid={fg_after} unchanged, hwnd=0x{ui['shot_button_window_id']:x})")
            finally:
                client.quit()

    print("PASS: WT00 trial passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
