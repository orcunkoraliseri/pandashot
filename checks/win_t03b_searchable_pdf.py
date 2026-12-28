"""WT03b: Searchable PDF invisible 3 Tr text layer, Turkish boxes, render equality, and fallbacks."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata

import pikepdf
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402
import win_t02_pdf as wt02  # noqa: E402
import win_t03a_ocr as wt03a  # noqa: E402

FONT_PATH = r"C:\Windows\Fonts\arial.ttf"
TURKISH_REQUIRED = "çğıİöşü"
FRENCH_REQUIRED = "éèêàçùôîœ"


def render_test_image(path: Path) -> bytes:
    srgb, _ = wt02.load_profiles()
    img = Image.new("RGB", (1800, 900), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        (36, 90, 90, "Accurate searchable document capture"),
        (28, 160, 220, "İstanbul çalışma dağıtım ışık örnek şeffaf üretim"),
        (32, 90, 340, "Güneş öğrenci ağaç bilgisayar ekran görsel kalite"),
        (26, 200, 460, "Çerçeve Örnek Şekil İnceleme Üstün Doğrulama"),
    ]
    for size_px, x_pos, y_pos, text in lines:
        font = ImageFont.truetype(FONT_PATH, size_px)
        draw.text((x_pos, y_pos), text, font=font, fill=(10, 10, 10))
    img.save(path, format="PNG", icc_profile=srgb)
    return srgb


def render_french_test_image(path: Path) -> bytes:
    srgb, _ = wt02.load_profiles()
    img = Image.new("RGB", (1800, 600), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        (34, 90, 100, "Café résumé élève château français cœur hôte îlot où déjà"),
        (30, 120, 240, "Capture d'écran précise, fenêtre, paramètre, sécurité, voilà"),
    ]
    for size_px, x_pos, y_pos, text in lines:
        font = ImageFont.truetype(FONT_PATH, size_px)
        draw.text((x_pos, y_pos), text, font=font, fill=(10, 10, 10))
    img.save(path, format="PNG", icc_profile=srgb)
    return srgb


def strip_text_layer(src_pdf: Path, dst_pdf: Path) -> None:
    with pikepdf.open(src_pdf) as pdf:
        page = pdf.pages[0]
        raw = bytes(page.Contents.read_bytes()).decode("latin1")
        stripped = re.sub(r"BT\b.*?\bET\s*", "", raw, flags=re.S)
        page.Contents = pdf.make_stream(stripped.encode("latin1"))
        pdf.save(dst_pdf)


def render_pdf_rgb(pdf_path: Path, scale: float = 1.0) -> Image.Image:
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        return doc[0].render(scale=scale).to_pil().convert("RGB")
    finally:
        doc.close()


def check_invisible_mode(pdf_path: Path) -> tuple[bool, str]:
    with pikepdf.open(pdf_path) as pdf:
        ops = list(pikepdf.parse_content_stream(pdf.pages[0]))
        tr_values: list[int] = []
        has_bad_ink = False
        in_text = False
        for operands, operator in ops:
            op = str(operator)
            if op == "BT":
                in_text = True
            elif op == "ET":
                in_text = False
            elif in_text and op == "Tr" and len(operands) == 1:
                tr_values.append(int(operands[0]))
            elif in_text and op in ("rg", "RG", "g", "G"):
                has_bad_ink = True
    if has_bad_ink:
        return False, "Text block sets ink colour instead of 3 Tr"
    if not tr_values or any(v != 3 for v in tr_values):
        return False, f"Unexpected Tr values: {set(tr_values)}"
    return True, f"All {len(tr_values)} text blocks use 3 Tr"


def check_render_identical(pdf_path: Path) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03b_rnd_") as tmp_name:
        no_text = Path(tmp_name) / "notext.pdf"
        strip_text_layer(pdf_path, no_text)
        im_with = render_pdf_rgb(pdf_path, scale=1.0)
        im_without = render_pdf_rgb(no_text, scale=1.0)
        if im_with.size != im_without.size or im_with.tobytes() != im_without.tobytes():
            return False, "Rendering differed between searchable and image-only PDF"
    return True, f"0 pixel diffs ({im_with.width}x{im_with.height})"


def extract_pdf_word_boxes(pdf_path: Path) -> tuple[str, list[tuple[str, tuple[float, float, float, float]]]]:
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        tp = doc[0].get_textpage()
        full_text = unicodedata.normalize("NFC", tp.get_text_range())
        n_chars = tp.count_chars()
        words: list[tuple[str, tuple[float, float, float, float]]] = []
        cur_chars: list[str] = []
        cur_boxes: list[tuple[float, float, float, float]] = []

        def flush() -> None:
            if cur_chars and cur_boxes:
                words.append((
                    unicodedata.normalize("NFC", "".join(cur_chars)),
                    (
                        min(b[0] for b in cur_boxes),
                        min(b[1] for b in cur_boxes),
                        max(b[2] for b in cur_boxes),
                        max(b[3] for b in cur_boxes),
                    ),
                ))
            cur_chars.clear()
            cur_boxes.clear()

        for idx in range(n_chars):
            ch = tp.get_text_range(idx, 1)
            if not ch or ch.isspace():
                flush()
                continue
            box = tp.get_charbox(idx, loose=True)
            cur_chars.append(ch)
            cur_boxes.append((float(box[0]), float(box[1]), float(box[2]), float(box[3])))
        flush()
        return full_text, words
    finally:
        doc.close()


def check_text_and_boxes(
    pdf_path: Path,
    ocr_words: list[dict[str, object]],
    page_h_pt: float,
    scale: float,
    required_chars: str = TURKISH_REQUIRED,
) -> tuple[bool, str]:
    full_text, pdf_words = extract_pdf_word_boxes(pdf_path)
    missing_req = [ch for ch in required_chars if ch not in full_text]
    if missing_req:
        return False, f"Missing required characters in PDF text: {missing_req}"

    missing_words = []
    used = [False] * len(pdf_words)
    max_err = 0.0
    for ow in ocr_words:
        txt = unicodedata.normalize("NFC", str(ow["text"]).strip())
        if not txt:
            continue
        if txt not in full_text:
            missing_words.append(txt)
            continue
        ex_l = float(ow["left_px"]) / scale
        ex_r = (float(ow["left_px"]) + float(ow["width_px"])) / scale
        ex_t = page_h_pt - float(ow["top_px"]) / scale
        ex_b = page_h_pt - (float(ow["top_px"]) + float(ow["height_px"])) / scale

        best_idx = -1
        best_err = 1e18
        for p_idx, (pw_txt, (pl, pb, pr, pt)) in enumerate(pdf_words):
            if used[p_idx] or pw_txt != txt:
                continue
            err = max(abs(pl - ex_l), abs(pb - ex_b), abs(pr - ex_r), abs(pt - ex_t))
            if err < best_err:
                best_err = err
                best_idx = p_idx
        if best_idx < 0:
            missing_words.append(f"{txt}(box)")
            continue
        used[best_idx] = True
        max_err = max(max_err, best_err)
        if best_err > 1.0:
            return False, f"Word '{txt}' box error {best_err:.3f} pt > 1.0 pt"
    if missing_words:
        return False, f"Missing OCR words in PDF: {missing_words[:10]}"
    return True, f"{len(ocr_words)} words verified, max_box_err={max_err:.3f} pt"


def run_negative_self_tests(valid_pdf: Path, ocr_words: list[dict[str, object]], page_h_pt: float, scale: float) -> None:
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03b_neg_") as tmp_name:
        tmp = Path(tmp_name)
        vis_pdf = tmp / "visible.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            page = pdf.pages[0]
            page.Contents = pdf.make_stream(bytes(page.Contents.read_bytes()).replace(b"3 Tr", b"0 Tr"))
            pdf.save(vis_pdf)
        if check_invisible_mode(vis_pdf)[0]:
            raise RuntimeError("Negative test accepted 0 Tr mode.")

        shifted = [dict(w) for w in ocr_words]
        shifted[0]["left_px"] = int(shifted[0]["left_px"]) + 40
        if check_text_and_boxes(valid_pdf, shifted, page_h_pt, scale)[0]:
            raise RuntimeError("Negative test accepted shifted word box.")
    print("Negative self-tests PASS: rejected 0 Tr mode and shifted word box.")


def run_fallback_tests(exe: Path, png_path: Path, src_rgb: Image.Image, icc: bytes) -> None:
    tess_src = exe.parent / "tesseract.exe"
    if not tess_src.is_file():
        tess_src = wc.REPO_ROOT / "src-tauri" / "binaries" / "tesseract-x86_64-pc-windows-gnu.exe"
    tessdata_src = exe.parent / "tessdata"
    if not tessdata_src.is_dir():
        tessdata_src = wc.REPO_ROOT / "src-tauri" / "resources" / "tesseract" / "tessdata"

    # 1. Missing tessdata -> still saves valid exact image-only PDF with warning
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03b_nodata_") as tmp_name:
        tmp = Path(tmp_name)
        app_dir = tmp / "app"
        app_dir.mkdir()
        exe_copy = app_dir / "pandashot.exe"
        shutil.copy2(exe, exe_copy)
        wv_dll = exe.parent / "WebView2Loader.dll"
        if wv_dll.is_file():
            shutil.copy2(wv_dll, app_dir / "WebView2Loader.dll")
        shutil.copy2(tess_src, app_dir / "tesseract.exe")
        out_dir = tmp / "out"
        st_file = tmp / "status.json"
        proc = subprocess.run(
            [
                str(exe_copy),
                "--image",
                str(png_path),
                "--scale",
                "2",
                "--out",
                str(out_dir),
                "--title",
                "NoTessdata",
                "--status-file",
                str(st_file),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Missing-tessdata fallback exited {proc.returncode}")
        st = json.loads(st_file.read_text(encoding="utf-8"))
        if not st.get("ocr_warning"):
            raise RuntimeError("Missing-tessdata fallback emitted no ocr_warning")
        ok_pdf, msg = wt02.verify_pdf_exact(Path(st["pdf_path"]), src_rgb, icc, 2.0)
        if not ok_pdf:
            raise RuntimeError(f"Missing-tessdata PDF invalid: {msg}")
        print(f"Missing-tessdata fallback PASS: {msg}")

    # 2. Forced 20 s timeout -> kills hung process and still saves valid image-only PDF
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03b_hang_") as tmp_name:
        tmp = Path(tmp_name)
        app_dir = tmp / "app"
        app_dir.mkdir()
        exe_copy = app_dir / "pandashot.exe"
        shutil.copy2(exe, exe_copy)
        wv_dll = exe.parent / "WebView2Loader.dll"
        if wv_dll.is_file():
            shutil.copy2(wv_dll, app_dir / "WebView2Loader.dll")
        shutil.copytree(tessdata_src, app_dir / "tessdata")
        pid_file = tmp / "hang.pid"
        wt03a.build_sleeper_exe(app_dir / "tesseract.exe", pid_file)
        out_dir = tmp / "out"
        st_file = tmp / "status.json"
        t0 = time.monotonic()
        proc = subprocess.run(
            [
                str(exe_copy),
                "--image",
                str(png_path),
                "--scale",
                "2",
                "--out",
                str(out_dir),
                "--title",
                "TimeoutFallback",
                "--status-file",
                str(st_file),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=35,
        )
        elapsed = time.monotonic() - t0
        if proc.returncode != 0 or not (19.0 <= elapsed <= 26.0):
            raise RuntimeError(f"Timeout fallback rc={proc.returncode}, elapsed={elapsed:.2f}s")
        hung_pid = int(pid_file.read_text(encoding="utf-8").strip())
        time.sleep(0.3)
        if wt03a.is_pid_alive(hung_pid):
            raise RuntimeError(f"Hung PID {hung_pid} survived timeout!")
        st = json.loads(st_file.read_text(encoding="utf-8"))
        if not st.get("ocr_warning"):
            raise RuntimeError("Timeout fallback emitted no ocr_warning")
        ok_pdf, msg = wt02.verify_pdf_exact(Path(st["pdf_path"]), src_rgb, icc, 2.0)
        if not ok_pdf:
            raise RuntimeError(f"Timeout fallback PDF invalid: {msg}")
        print(f"Timeout fallback PASS ({elapsed:.2f}s, PID {hung_pid} gone): {msg}")


def main() -> int:
    print("=== WT03b: Searchable PDF text layer verification ===")
    exe = wc.get_exe_path()
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03b_") as tmp_name:
        tmp = Path(tmp_name)
        png_path = tmp / "searchable.png"
        icc = render_test_image(png_path)
        with Image.open(png_path) as im:
            src_rgb = im.convert("RGB")

        ocr_st = tmp / "ocr.json"
        subprocess.run(
            [str(exe), "--ocr-only", "--image", str(png_path), "--scale", "2", "--status-file", str(ocr_st)],
            check=True,
            capture_output=True,
            text=True,
        )
        ocr_words = json.loads(ocr_st.read_text(encoding="utf-8"))["words"]
        if not ocr_words:
            raise RuntimeError("OCR returned zero words.")

        out_dir = tmp / "out"
        st_file = tmp / "status.json"
        subprocess.run(
            [
                str(exe),
                "--image",
                str(png_path),
                "--scale",
                "2",
                "--out",
                str(out_dir),
                "--title",
                "Searchable",
                "--status-file",
                str(st_file),
            ],
            check=True,
        )
        st = json.loads(st_file.read_text(encoding="utf-8"))
        pdf_path = Path(st["pdf_path"])
        page_h_pt = src_rgb.height / 2.0

        ok_t02, msg_t02 = wt02.verify_pdf_exact(pdf_path, src_rgb, icc, 2.0)
        if not ok_t02:
            raise RuntimeError(f"T02 check failed on searchable PDF: {msg_t02}")
        print(f"T02 exactness on searchable PDF PASS: {msg_t02}")

        ok_tr, msg_tr = check_invisible_mode(pdf_path)
        if not ok_tr:
            raise RuntimeError(msg_tr)
        print(f"Invisible mode PASS: {msg_tr}")

        ok_rnd, msg_rnd = check_render_identical(pdf_path)
        if not ok_rnd:
            raise RuntimeError(msg_rnd)
        print(f"Render equality PASS: {msg_rnd}")

        ok_box, msg_box = check_text_and_boxes(pdf_path, ocr_words, page_h_pt, 2.0, TURKISH_REQUIRED)
        if not ok_box:
            raise RuntimeError(msg_box)
        print(f"Text & boxes (EN+TR) PASS: {msg_box}")

        # French searchable PDF check (--lang fr)
        fr_png = tmp / "searchable_fr.png"
        fr_icc = render_french_test_image(fr_png)
        with Image.open(fr_png) as fim:
            fr_rgb = fim.convert("RGB")
        fr_ocr_st = tmp / "ocr_fr.json"
        subprocess.run(
            [str(exe), "--ocr-only", "--lang", "fr", "--image", str(fr_png), "--scale", "2", "--status-file", str(fr_ocr_st)],
            check=True,
            capture_output=True,
            text=True,
        )
        fr_words = json.loads(fr_ocr_st.read_text(encoding="utf-8"))["words"]
        fr_out = tmp / "out_fr"
        fr_st = tmp / "status_fr.json"
        subprocess.run(
            [
                str(exe),
                "--image",
                str(fr_png),
                "--lang",
                "fr",
                "--scale",
                "2",
                "--out",
                str(fr_out),
                "--title",
                "SearchableFr",
                "--status-file",
                str(fr_st),
            ],
            check=True,
        )
        fr_pdf = Path(json.loads(fr_st.read_text(encoding="utf-8"))["pdf_path"])
        ok_fr_t02, msg_fr_t02 = wt02.verify_pdf_exact(fr_pdf, fr_rgb, fr_icc, 2.0)
        if not ok_fr_t02:
            raise RuntimeError(f"French T02 check failed: {msg_fr_t02}")
        ok_fr_tr, msg_fr_tr = check_invisible_mode(fr_pdf)
        if not ok_fr_tr:
            raise RuntimeError(msg_fr_tr)
        ok_fr_rnd, msg_fr_rnd = check_render_identical(fr_pdf)
        if not ok_fr_rnd:
            raise RuntimeError(msg_fr_rnd)
        ok_fr_box, msg_fr_box = check_text_and_boxes(fr_pdf, fr_words, fr_rgb.height / 2.0, 2.0, FRENCH_REQUIRED)
        if not ok_fr_box:
            raise RuntimeError(f"French boxes failed: {msg_fr_box}")
        print(f"French searchable PDF PASS: {msg_fr_box} ({msg_fr_rnd})")

        run_negative_self_tests(pdf_path, ocr_words, page_h_pt, 2.0)
        run_fallback_tests(exe, png_path, src_rgb, icc)

    print("PASS: WT03b searchable PDF checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
