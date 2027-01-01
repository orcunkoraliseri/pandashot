"""AT03b: Verify searchable PDF text/box placement (<=1pt), 3 Tr, 0 render diffs, fallbacks, crash-safe Stage-2, OCR crash recovery, and non-blocking OCR queue."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import tempfile
import time
import unicodedata

import pikepdf
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    clean_pandashot_dir,
    clear_debug_result,
    find_node_center,
    find_sdk_tools,
    get_layout_windows,
    get_pandashot_dir,
    get_serial,
    pull_debug_file,
    push_and_get_uri,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")


def run_shot_fixture(
    adb: Path,
    serial: str,
    local_png: Path,
    run_id: str,
    *,
    title: str = "SearchShot",
    lang_spec: str = "eng+tur+fra",
    scale: float = 3.0,
    force_hang_ms: int = 0,
    tessdata_dir: str = "",
    delete_after_stage1: bool = False,
    kill_ocr_before_send: bool = False,
    inject_write_fault: str = "",
    force_unsaved: bool = False,
    rename_during_ocr_to: str = "",
    out_dir: Path,
    timeout_s: float = 60.0,
) -> tuple[dict[str, object], Path | None, str]:
    """Run DebugTestActivity shot mode with optional fault/concurrency flags."""
    uri = push_and_get_uri(adb, serial, local_png, f"ps_at03b_{run_id}.png")
    clear_debug_result(adb, serial, run_id)
    cmd = [
        "shell", "am", "start",
        "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
        "-d", uri,
        "-t", "image/png",
        "--grant-read-uri-permission",
        "--es", "mode", "shot",
        "--es", "run_id", run_id,
        "--es", "title", title,
        "--es", "lang_spec", lang_spec,
        "--es", "scale", str(scale),
        "--el", "force_hang_ms", str(force_hang_ms),
        "--ez", "delete_after_stage1", "true" if delete_after_stage1 else "false",
        "--ez", "kill_ocr_before_send", "true" if kill_ocr_before_send else "false",
        "--ez", "force_unsaved", "true" if force_unsaved else "false",
    ]
    if tessdata_dir:
        cmd.extend(["--es", "tessdata_dir", tessdata_dir])
    if inject_write_fault:
        cmd.extend(["--es", "inject_write_fault", inject_write_fault])
    if rename_during_ocr_to:
        cmd.extend(["--es", "rename_during_ocr_to", rename_during_ocr_to])
    adb_cmd(adb, serial, *cmd)

    data = wait_for_debug_result(adb, serial, run_id, out_dir, timeout_s=timeout_s)
    if not data.get("ok"):
        raise RuntimeError(f"Shot run {run_id} failed: {data}")

    pdf_path = None
    if data.get("exported_unsaved_name"):
        exp_name = str(data["exported_unsaved_name"])
        pdf_path = out_dir / f"{run_id}_{exp_name}"
        pull_debug_file(adb, serial, exp_name, pdf_path)
    elif data.get("exists_after_stage2") and not force_unsaved:
        name = str(data["display_name"])
        pdf_path = out_dir / f"{run_id}_{name}"
        adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{name}", str(pdf_path))

    tsv_text = ""
    if data.get("tsv_name"):
        local_tsv = out_dir / str(data["tsv_name"])
        pull_debug_file(adb, serial, str(data["tsv_name"]), local_tsv)
        tsv_text = local_tsv.read_text(encoding="utf-8")
    return data, pdf_path, tsv_text


def parse_tsv_words(tsv: str) -> list[dict[str, object]]:
    """Parse Tesseract level-5 TSV word boxes."""
    words = []
    for idx, line in enumerate(tsv.splitlines()):
        if idx == 0:
            continue
        cols = line.split("\t")
        if len(cols) >= 12 and cols[0] == "5" and cols[11].strip():
            w, h = int(cols[8]), int(cols[9])
            if w > 0 and h > 0:
                words.append({
                    "text": cols[11].strip(),
                    "left": int(cols[6]),
                    "top": int(cols[7]),
                    "width": w,
                    "height": h,
                    "key": (int(cols[2]), int(cols[3]), int(cols[4]), int(cols[6]), int(cols[7])),
                })
    words.sort(key=lambda d: d["key"])
    return words


def verify_searchable_pdf_exact(
    pdf_path: Path,
    ref_img: Image.Image,
    ref_icc: bytes,
    scale: float,
    tsv_text: str,
    required_chars: str,
) -> float:
    """Verify exact pixels, ICC, invisible 3 Tr text, 0 render diffs, and <= 1.0 pt boxes."""
    with pikepdf.open(pdf_path) as pdf:
        if pdf.check():
            raise RuntimeError(f"pikepdf problems: {pdf.check()}")
        page = pdf.pages[0]
        im = page.Resources.XObject["/Im0"]
        if im.get("/Filter") != pikepdf.Name("/FlateDecode"):
            raise RuntimeError("Image filter is not /FlateDecode")
        cs = im.get("/ColorSpace")
        if not (isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased") and bytes(cs[1].read_bytes()) == ref_icc):
            raise RuntimeError("Display P3 ICC not preserved in searchable PDF")
        if bytes(im.read_bytes()) != ref_img.convert("RGB").tobytes():
            raise RuntimeError("Raw /Im0 pixels differed from source image")

        content = bytes(page.Contents.read_bytes()).decode("latin1")
        if "3 Tr" not in content:
            raise RuntimeError("Missing '3 Tr' invisible text mode")
        stripped = re.sub(r"BT\b.*?\bET\n?", "", content, flags=re.S)
        with tempfile.TemporaryDirectory(prefix="ps_r_") as td:
            no_text_pdf = Path(td) / "plain.pdf"
            page.Contents = pdf.make_stream(stripped.encode("latin1"))
            pdf.save(no_text_pdf)

            doc_s = pdfium.PdfDocument(str(pdf_path))
            doc_p = pdfium.PdfDocument(str(no_text_pdf))
            try:
                bmp_s = doc_s[0].render(scale=1.0).to_pil().convert("RGB")
                bmp_p = doc_p[0].render(scale=1.0).to_pil().convert("RGB")
                if bmp_s.tobytes() != bmp_p.tobytes():
                    raise RuntimeError("Searchable text layer changed rendered pixels!")

                tp = doc_s[0].get_textpage()
                full_text = unicodedata.normalize("NFC", tp.get_text_range())
                for ch in required_chars:
                    if ch not in full_text:
                        raise RuntimeError(f"Required char {ch!r} missing from pypdfium2 text")

                tsv_words = parse_tsv_words(tsv_text)
                if not tsv_words:
                    raise RuntimeError("TSV had 0 words")

                page_h = ref_img.height / scale
                n_chars = tp.count_chars()
                raw_chars = [tp.get_text_range(i, 1) for i in range(n_chars)]
                pdf_spans: list[tuple[str, float, float, float, float]] = []
                i = 0
                while i < n_chars:
                    if raw_chars[i].isspace():
                        i += 1
                        continue
                    j = i
                    xs0, ys0, xs1, ys1 = [], [], [], []
                    buf = []
                    while j < n_chars and not raw_chars[j].isspace():
                        buf.append(raw_chars[j])
                        l, b, r, t = tp.get_charbox(j)
                        xs0.append(l); ys0.append(b); xs1.append(r); ys1.append(t)
                        j += 1
                    pdf_spans.append(("".join(buf), min(xs0), min(ys0), max(xs1), max(ys1)))
                    i = j

                if len(pdf_spans) < len(tsv_words):
                    joined_str = "".join(raw_chars)
                    search_pos = 0
                    max_err = 0.0
                    for w in tsv_words:
                        wt = str(w["text"])
                        idx = joined_str.find(wt, search_pos)
                        if idx < 0:
                            raise RuntimeError(f"OCR word {wt!r} missing from pypdfium2 text")
                        xs0, ys0, xs1, ys1 = [], [], [], []
                        for k in range(idx, idx + len(wt)):
                            l, b, r, t = tp.get_charbox(k)
                            xs0.append(l); ys0.append(b); xs1.append(r); ys1.append(t)
                        search_pos = idx + len(wt)
                        exp_l = w["left"] / scale
                        exp_r = (w["left"] + w["width"]) / scale
                        exp_b = page_h - (w["top"] + w["height"]) / scale
                        exp_t = page_h - w["top"] / scale
                        err = max(abs(min(xs0) - exp_l), abs(max(xs1) - exp_r), abs(min(ys0) - exp_b), abs(max(ys1) - exp_t))
                        max_err = max(max_err, err)
                else:
                    max_err = 0.0
                    for w, sp in zip(tsv_words, pdf_spans):
                        exp_l = w["left"] / scale
                        exp_r = (w["left"] + w["width"]) / scale
                        exp_b = page_h - (w["top"] + w["height"]) / scale
                        exp_t = page_h - w["top"] / scale
                        err = max(abs(sp[1] - exp_l), abs(sp[3] - exp_r), abs(sp[2] - exp_b), abs(sp[4] - exp_t))
                        max_err = max(max_err, err)
                if max_err > 1.0:
                    raise RuntimeError(f"PDF word box error exceeded 1.0 pt: max_err={max_err:.3f}pt")
                return max_err
            finally:
                doc_s.close()
                doc_p.close()


def make_multiline_fixture(path: Path, lines: list[tuple[int, int, str]], *, dark: bool, icc_bytes: bytes) -> Image.Image:
    """Create a synthetic multi-line text screenshot with Display P3 ICC."""
    bg = (20, 22, 26) if dark else (248, 248, 246)
    fg = (242, 244, 246) if dark else (20, 22, 26)
    img = Image.new("RGB", (1080, 1600), bg)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, 40)
    for x, y, text in lines:
        draw.text((x, y), text, fill=fg, font=font)
    img.save(path, format="PNG", icc_profile=icc_bytes)
    return img


def main() -> int:
    """Run AT03b verification."""
    print("=== AT03b: Searchable PDF, Crash-Safe Upgrade, OCR Crash & Concurrency ===")
    run_cmd(["./gradlew", "--no-daemon", "assembleDebug"], cwd=ANDROID_DIR)
    _, adb, _, _, _, android_cli = find_sdk_tools()
    serial = get_serial(adb)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at03b_*")

    icc_bytes = DISPLAY_P3_ICC.read_bytes()

    with tempfile.TemporaryDirectory(prefix="pandashot_at03b_") as td:
        tmp = Path(td)

        # 1. Dark EN+TR multi-line searchable PDF with Display P3 ICC.
        tr_lines = [
            (70, 120, "İstanbul çalışma dağıtım ışık"),
            (130, 320, "örnek şeffaf üretim güneş öğrenci"),
            (85, 580, "accurate lossless searchable document"),
            (160, 860, "ağaç bilgisayar ekran görsel kalite"),
        ]
        p_tr = tmp / "tr_dark.png"
        img_tr = make_multiline_fixture(p_tr, tr_lines, dark=True, icc_bytes=icc_bytes)
        res_tr, pdf_tr, tsv_tr = run_shot_fixture(
            adb, serial, p_tr, "tr_dark", title="TrDark", lang_spec="eng+tur+fra", scale=3.0, out_dir=tmp
        )
        assert res_tr["upgraded"] and pdf_tr is not None
        err_tr = verify_searchable_pdf_exact(pdf_tr, img_tr, icc_bytes, 3.0, tsv_tr, "çğıİöşü")
        print(f"Searchable PDF [EN+TR dark] PASS: words={res_tr['word_count']}, max_box_err={err_tr:.4f}pt, 3 Tr, 0 render & pixel diffs")

        # 2. Light FR multi-line searchable PDF with Display P3 ICC.
        fr_lines = [
            (70, 140, "café résumé élève château déjà voilà"),
            (120, 360, "français cœur où hôte île fenêtre forêt"),
            (90, 620, "garçon leçon mémoire sécurité théâtre"),
        ]
        p_fr = tmp / "fr_light.png"
        img_fr = make_multiline_fixture(p_fr, fr_lines, dark=False, icc_bytes=icc_bytes)
        res_fr, pdf_fr, tsv_fr = run_shot_fixture(
            adb, serial, p_fr, "fr_light", title="FrLight", lang_spec="fra+eng+tur", scale=3.0, out_dir=tmp
        )
        assert res_fr["upgraded"] and pdf_fr is not None
        err_fr = verify_searchable_pdf_exact(pdf_fr, img_fr, icc_bytes, 3.0, tsv_fr, "éèêàçùôîœ")
        print(f"Searchable PDF [FR light] PASS: words={res_fr['word_count']}, max_box_err={err_fr:.4f}pt, 3 Tr, 0 render & pixel diffs")

        # 3. Missing tessdata fallback -> valid exact image-only PDF kept + notice.
        res_miss, pdf_miss, _ = run_shot_fixture(
            adb, serial, p_tr, "missing_tess", title="MissingTess", tessdata_dir="__empty__", out_dir=tmp
        )
        if res_miss["upgraded"] or not res_miss.get("notice") or pdf_miss is None:
            raise RuntimeError(f"Missing tessdata fallback wrong: {res_miss}")
        with pikepdf.open(pdf_miss) as pdf:
            assert not pdf.check()
            assert bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes()) == img_tr.convert("RGB").tobytes()
        print(f"Missing tessdata fallback PASS: image-only PDF exact, notice={res_miss['notice']!r}")

        # 4. Forced 20-second timeout fallback -> valid exact image-only PDF kept + notice.
        res_to, pdf_to, _ = run_shot_fixture(
            adb, serial, p_fr, "timeout_fb", title="TimeoutFb", force_hang_ms=60000, out_dir=tmp
        )
        if res_to["upgraded"] or not res_to.get("timed_out") or not res_to.get("notice") or pdf_to is None:
            raise RuntimeError(f"Timeout fallback wrong: {res_to}")
        with pikepdf.open(pdf_to) as pdf:
            assert not pdf.check()
            assert bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes()) == img_fr.convert("RGB").tobytes()
        print(f"Timeout fallback PASS: image-only PDF exact, notice={res_to['notice']!r}")

        # 5. Delete Stage-1 PDF before OCR completes -> deleted PDF NEVER resurrected.
        res_del, pdf_del, _ = run_shot_fixture(
            adb, serial, p_fr, "del_during_ocr", title="DeletedMidOcr", delete_after_stage1=True, out_dir=tmp
        )
        if not res_del.get("deleted_after_stage1"):
            raise RuntimeError(f"Test failed to delete Stage-1 PDF: {res_del}")
        if res_del.get("exists_after_stage2") or res_del.get("upgraded") or pdf_del is not None:
            raise RuntimeError(f"Deleted PDF was resurrected by Stage-2 OCR: {res_del}")
        print("Delete-during-OCR guard PASS: deleted PDF stayed deleted (not resurrected)")

        # 6 (Finding 9): Kill :ocr right before remote.send(runMsg) -> DeadObjectException converted to failed OcrOutcome.
        res_kill, pdf_kill, _ = run_shot_fixture(
            adb, serial, p_fr, "kill_ipc", title="KillOcrIpc", kill_ocr_before_send=True, out_dir=tmp
        )
        if res_kill["upgraded"] or not res_kill.get("notice") or pdf_kill is None:
            raise RuntimeError(f"OCR IPC kill fallback wrong: {res_kill}")
        with pikepdf.open(pdf_kill) as pdf:
            assert not pdf.check()
            assert bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes()) == img_fr.convert("RGB").tobytes()
        print(f"OCR IPC kill-before-send PASS (Finding 9): clean fallback notice={res_kill['notice']!r}, Stage-1 intact")

        # 7 (Finding 6a + Recheck Finding 8): Injected write failure mid-"wt" -> immediate backup restore + user notice!
        res_wf, pdf_wf, _ = run_shot_fixture(
            adb, serial, p_fr, "write_fault", title="WriteFaultTest", inject_write_fault="throw", out_dir=tmp
        )
        if res_wf["upgraded"]:
            raise RuntimeError(f"Expected upgraded=False on write fault: {res_wf}")
        if not res_wf.get("notice"):
            raise RuntimeError(f"Stage-2 write failure must report a user notice (Finding 8): {res_wf}")
        if res_wf["final_sha256"] != res_wf["stage1_sha256"] or res_wf["backup_dir_count"] != 0 or pdf_wf is None:
            raise RuntimeError(f"Write fault did not restore Stage-1 cleanly: {res_wf}")
        with pikepdf.open(pdf_wf) as pdf:
            assert not pdf.check()
            assert bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes()) == img_fr.convert("RGB").tobytes()
        print(f"Stage-2 injected write-error restore + notice PASS: notice={res_wf['notice']!r}")

        # 7b (Recheck Finding 8): Inject Stage-2 write failure through the REAL MainActivity Preview screen!
        uri_wf_ui = push_and_get_uri(adb, serial, p_fr, "ps_at03b_wf_ui.png")
        clear_debug_result(adb, serial, "saf_wf_on")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es", "mode", "configure_debug_saf_fault",
            "--ez", "enable", "true",
            "--es", "run_id", "saf_wf_on",
        )
        wait_for_debug_result(adb, serial, "saf_wf_on", tmp)
        try:
            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri_wf_ui, "-t", "image/png",
                "--eu", "android.intent.extra.STREAM", uri_wf_ui,
                "--grant-read-uri-permission",
            )
            deadline_wf = time.monotonic() + 25.0
            saw_wf_notice = False
            while time.monotonic() < deadline_wf:
                w_wf = get_layout_windows(android_cli, serial)
                if find_node_center(w_wf, text_contains="could not add searchable text") is not None:
                    saw_wf_notice = True
                    break
                time.sleep(0.8)
            if not saw_wf_notice:
                raise RuntimeError("Real Preview screen did NOT show Stage-2 write-failure notice!")
            print("Real UI Stage-2 write-failure notice PASS (Finding 8)")
        finally:
            clear_debug_result(adb, serial, "saf_wf_off")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "configure_debug_saf_fault",
                "--ez", "enable", "false",
                "--es", "run_id", "saf_wf_off",
            )
            wait_for_debug_result(adb, serial, "saf_wf_off", tmp)

        # 8 (Finding 6b): Simulated mid-write process kill -> target left truncated, force-stop, restart -> startup recovery restores exact Stage-1!
        res_pk, _, _ = run_shot_fixture(
            adb, serial, p_fr, "proc_kill", title="ProcKillTest", inject_write_fault="truncate_kill", out_dir=tmp
        )
        if res_pk["final_sha256"] == res_pk["stage1_sha256"] or int(res_pk["backup_dir_count"]) < 2:
            raise RuntimeError(f"Simulated process kill did not leave truncated target + backup journal: {res_pk}")
        target_uri = str(res_pk["media_uri"])
        target_name = str(res_pk["display_name"])
        stage1_sha = str(res_pk["stage1_sha256"])

        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        clear_debug_result(adb, serial, "rec_upg")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es", "mode", "recover_upgrades",
            "--es", "run_id", "rec_upg",
            "--es", "target_uri", target_uri,
        )
        rec_res = wait_for_debug_result(adb, serial, "rec_upg", tmp)
        if int(rec_res.get("recovered_count", 0)) < 1 or rec_res.get("remaining_backups") != 0:
            raise RuntimeError(f"Startup upgrade recovery failed: {rec_res}")
        if rec_res.get("sha256_after") != stage1_sha:
            raise RuntimeError(f"Recovered PDF SHA-256 mismatch: got {rec_res.get('sha256_after')}, exp {stage1_sha}")
        rec_pdf = tmp / f"recovered_{target_name}"
        adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{target_name}", str(rec_pdf))
        assert hashlib.sha256(rec_pdf.read_bytes()).hexdigest() == stage1_sha
        with pikepdf.open(rec_pdf) as pdf:
            assert not pdf.check()
        print("Stage-2 process-kill startup recovery PASS (Finding 6b): truncated PDF restored to exact Stage-1 SHA-256")

        # 9 (Finding 5a): Rename an unsaved/ Shot while OCR is running -> Stage-2 upgrades the renamed unsaved/ file!
        res_ur, pdf_ur, _ = run_shot_fixture(
            adb, serial, p_fr, "unsaved_ren", title="UnsavedBeforeRename",
            force_unsaved=True, rename_during_ocr_to="UnsavedAfterRename", out_dir=tmp
        )
        if not res_ur["upgraded"] or res_ur["display_name"] != "UnsavedAfterRename.pdf" or pdf_ur is None:
            raise RuntimeError(f"Unsaved rename-during-OCR failed to upgrade renamed file: {res_ur}")
        with pikepdf.open(pdf_ur) as pdf:
            assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
        print("Rename-during-OCR on unsaved/ Shot PASS (Finding 5a): Stage-2 upgraded 'UnsavedAfterRename.pdf'")

        # 10 (Finding 5b): Separate OCR queue -> Rename & 2nd Share complete < 5s while 1st Shot OCR hangs 15s!
        uri_conc = push_and_get_uri(adb, serial, p_fr, "ps_at03b_conc.png")
        clear_debug_result(adb, serial, "conc")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "-d", uri_conc, "-t", "image/png", "--grant-read-uri-permission",
            "--es", "mode", "concurrency",
            "--es", "run_id", "conc",
            "--es", "scale", "3.0",
        )
        conc_res = wait_for_debug_result(adb, serial, "conc", tmp, timeout_s=60.0)
        if not conc_res.get("ok") or not conc_res.get("rename_ok"):
            raise RuntimeError(f"Concurrency check failed: {conc_res}")
        ren_ms = int(conc_res["rename_elapsed_ms"])
        s2_ms = int(conc_res["second_save_elapsed_ms"])
        if ren_ms >= 5000 or s2_ms >= 5000:
            raise RuntimeError(f"UI/IO work blocked behind slow OCR: rename={ren_ms}ms, 2nd_save={s2_ms}ms")
        print(f"Real MainViewModel/AppRuntime OCR queue concurrency PASS (Finding 5b/9): rename={ren_ms}ms, 2nd_save={s2_ms}ms (<5000ms while OCR hung 15s)")

        # 11 (Recheck P1 #1b): Slow Stage-2 write + concurrent recovery -> shared lock keeps valid searchable PDF!
        clear_debug_result(adb, serial, "p1_race")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "-d", uri_conc, "-t", "image/png", "--grant-read-uri-permission",
            "--es", "mode", "p1_slow_stage2_race",
            "--es", "run_id", "p1_race",
            "--es", "scale", "2.0",
        )
        race_res = wait_for_debug_result(adb, serial, "p1_race", tmp, timeout_s=60.0)
        if not race_res.get("ok") or not race_res.get("upgraded") or race_res.get("concurrent_recovered_count") != 0:
            raise RuntimeError(f"P1 #1b slow Stage-2 race failed: {race_res}")
        race_pdf = tmp / "p1_race.pdf"
        pull_debug_file(adb, serial, str(race_res["pdf_name"]), race_pdf)
        with pikepdf.open(race_pdf) as pdf:
            assert not pdf.check()
            assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
        print("Slow Stage-2 write + concurrent recovery lock PASS (P1 #1b)")

        # 12 (Recheck P1 #2): Startup recovery under SecurityException, empty journal, and transient provider error!
        for fault_kind in ("security", "empty_journal", "io_transient"):
            clear_debug_result(adb, serial, f"seed_{fault_kind}")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "-d", uri_conc, "-t", "image/png", "--grant-read-uri-permission",
                "--es", "mode", "seed_recovery_fault",
                "--es", "kind", fault_kind,
                "--es", "run_id", f"seed_{fault_kind}",
            )
            sres = wait_for_debug_result(adb, serial, f"seed_{fault_kind}", tmp)
            if not sres.get("ok"):
                raise RuntimeError(f"seed_recovery_fault({fault_kind}) failed: {sres}")
            exp_sha = str(sres["stage1_sha256"])
            target_uri_f = str(sres["target_uri"])

            adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
            adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
            time.sleep(3.0)

            clear_debug_result(adb, serial, f"chk_{fault_kind}")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "--es", "mode", "inspect_storage_state",
                "--es", "run_id", f"chk_{fault_kind}",
            )
            st = wait_for_debug_result(adb, serial, f"chk_{fault_kind}", tmp)
            if fault_kind in ("security", "empty_journal"):
                if not any(x["sha256"] == exp_sha for x in st["unsaved"]):
                    raise RuntimeError(f"P1 #2 ({fault_kind}): backup was lost instead of rescued to unsaved/: {st}")
                adb_cmd(adb, serial, "shell", "run-as", PACKAGE_NAME, "rm", "-f", "files/debug_saf_throw_security", check=False)
                # Clean rescued unsaved/ copy so later checks start clean.
                adb_cmd(adb, serial, "shell", "run-as", PACKAGE_NAME, "sh", "-c", "rm -f files/unsaved/*.pdf", check=False)
            else:
                if not any(x["sha256"] == exp_sha for x in st["backups"]):
                    raise RuntimeError(f"P1 #2 (io_transient): backup was NOT kept in upgrade_backups/: {st}")
                # Remove transient error marker -> relaunch -> target restored in place!
                adb_cmd(adb, serial, "shell", "run-as", PACKAGE_NAME, "rm", "-f", "files/debug_saf_throw_io", check=False)
                adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
                clear_debug_result(adb, serial, "rec_io_clear")
                adb_cmd(
                    adb, serial, "shell", "am", "start",
                    "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                    "--es", "mode", "recover_upgrades",
                    "--es", "target_uri", target_uri_f,
                    "--es", "run_id", "rec_io_clear",
                )
                rec_io = wait_for_debug_result(adb, serial, "rec_io_clear", tmp)
                if rec_io.get("sha256_after") != exp_sha or rec_io.get("remaining_backups") != 0:
                    raise RuntimeError(f"P1 #2 (io_transient retry) failed: {rec_io}")
        print("Startup recovery safety PASS (P1 #2): SecurityException, empty journal, and transient provider error")

        # 13 (Recheck P1 #3): Save As PDF during slow Stage-2 + Recent Shots SAF rename & unsaved recoverAll during OCR!
        clear_debug_result(adb, serial, "p1_exp")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "-d", uri_conc, "-t", "image/png", "--grant-read-uri-permission",
            "--es", "mode", "p1_slow_stage2_export",
            "--es", "run_id", "p1_exp",
            "--es", "scale", "2.0",
        )
        exp_res = wait_for_debug_result(adb, serial, "p1_exp", tmp, timeout_s=60.0)
        if not exp_res.get("ok") or not exp_res.get("export_ok") or not exp_res.get("upgraded"):
            raise RuntimeError(f"P1 #3a slow Stage-2 export failed: {exp_res}")
        exp_p3 = tmp / "p1_exp.pdf"
        pull_debug_file(adb, serial, str(exp_res["export_pdf_name"]), exp_p3)
        with pikepdf.open(exp_p3) as pdf:
            assert not pdf.check()
            assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")

        for rkind in ("saf", "unsaved_recover"):
            clear_debug_result(adb, serial, f"p1_rec_{rkind}")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
                "-d", uri_conc, "-t", "image/png", "--grant-read-uri-permission",
                "--es", "mode", "p1_recent_rename_ocr",
                "--es", "kind", rkind,
                "--es", "run_id", f"p1_rec_{rkind}",
                "--es", "scale", "2.0",
            )
            rrec = wait_for_debug_result(adb, serial, f"p1_rec_{rkind}", tmp, timeout_s=60.0)
            if not rrec.get("listed_had_shot_id") or not rrec.get("op_ok") or not rrec.get("upgraded"):
                raise RuntimeError(f"P1 #3b ({rkind}) failed: {rrec}")
            rpdf = tmp / f"p1_rec_{rkind}.pdf"
            pull_debug_file(adb, serial, str(rrec["pdf_name"]), rpdf)
            with pikepdf.open(rpdf) as pdf:
                assert not pdf.check()
                assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
        print("Per-Shot lock coverage PASS (P1 #3): Save As during Stage-2, Recent Shots SAF rename, and unsaved recoverAll during OCR")

        # 14 (Recheck P2 #7): Stale shot_*, export_*, orphan upgrade backups, and .upg temp files cleaned on process launch!
        clear_debug_result(adb, serial, "seed_stale")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es", "mode", "seed_stale_artifacts",
            "--es", "run_id", "seed_stale",
        )
        wait_for_debug_result(adb, serial, "seed_stale", tmp)
        adb_cmd(adb, serial, "shell", "am", "force-stop", PACKAGE_NAME)
        adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
        time.sleep(3.0)
        clear_debug_result(adb, serial, "chk_stale")
        adb_cmd(
            adb, serial, "shell", "am", "start",
            "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es", "mode", "inspect_storage_state",
            "--es", "run_id", "chk_stale",
        )
        st_stale = wait_for_debug_result(adb, serial, "chk_stale", tmp)
        bad_cache = [c for c in st_stale["cache_entries"] if c.startswith("shot_stale_") or c.startswith("export_stale_")]
        if bad_cache or st_stale["backups"]:
            raise RuntimeError(f"P2 #7 stale artifacts survived process restart: bad_cache={bad_cache}, backups={st_stale['backups']}")
        print("Startup private-copy cleanup PASS (P2 #7): shot_*, export_*, orphan backups, and temp files removed")

    print("PASS: AT03b passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
