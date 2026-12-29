"""T03b verification: invisible searchable PDF text layer, boxes, and fallbacks."""

from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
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
import t02_pdf  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_APP = (
    REPO_ROOT
    / "src-tauri"
    / "target"
    / "universal-apple-darwin"
    / "release"
    / "bundle"
    / "macos"
    / "PandaShot.app"
)
SRGB_ICC_PATH = Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc")
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
TURKISH_REQUIRED = "çğıİöşü"


def get_app_path() -> Path:
    """Return target PandaShot.app path.

    Returns:
        Path to `.app` bundle.
    """
    override = os.environ.get("PANDASHOT_APP", "").strip()
    return Path(override) if override else DEFAULT_APP


def get_app_binary(app_path: Path) -> Path:
    """Return main Mach-O executable path inside app_path.

    Args:
        app_path: Bundle path.

    Returns:
        Executable path.
    """
    with (app_path / "Contents" / "Info.plist").open("rb") as handle:
        exec_name = str(plistlib.load(handle)["CFBundleExecutable"])
    return app_path / "Contents" / "MacOS" / exec_name


def render_test_image(path: Path) -> bytes:
    """Generate a fresh multi-line English + Turkish PNG with varied line heights.

    Args:
        path: Output PNG path.

    Returns:
        Raw ICC bytes embedded in the PNG.
    """
    icc = SRGB_ICC_PATH.read_bytes()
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
    img.save(path, format="PNG", icc_profile=icc)
    return icc


def strip_text_layer(src_pdf: Path, dst_pdf: Path) -> None:
    """Write a copy of src_pdf with all BT..ET text blocks removed.

    Args:
        src_pdf: Input searchable PDF.
        dst_pdf: Output image-only PDF.
    """
    with pikepdf.open(src_pdf) as pdf:
        page = pdf.pages[0]
        raw = bytes(page.Contents.read_bytes()).decode("latin1")
        stripped = re.sub(r"BT\b.*?\bET\s*", "", raw, flags=re.S)
        page.Contents = pdf.make_stream(stripped.encode("latin1"))
        pdf.save(dst_pdf)


def render_pdf_rgb(pdf_path: Path, scale: float = 1.0) -> Image.Image:
    """Render page 0 of a PDF with pypdfium2 to an RGB PIL image.

    Args:
        pdf_path: Path to PDF.
        scale: Rendering scale.

    Returns:
        Rendered RGB image.
    """
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        page = doc[0]
        bitmap = page.render(scale=scale)
        return bitmap.to_pil().convert("RGB")
    finally:
        doc.close()


def check_invisible_mode(pdf_path: Path) -> tuple[bool, str]:
    """Verify content stream uses invisible text mode (3 Tr), not ink colors.

    Args:
        pdf_path: PDF path to inspect.

    Returns:
        Tuple of (is_valid, reason).
    """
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
    if not tr_values:
        return False, "No Tr rendering mode operator found in text blocks"
    if any(v != 3 for v in tr_values):
        return False, f"Found non-invisible text rendering mode(s): {set(tr_values)}"
    return True, f"All {len(tr_values)} text blocks use 3 Tr"


def check_render_identical(pdf_path: Path) -> tuple[bool, str]:
    """Verify rendering with and without the text layer yields 0 pixel diffs.

    Args:
        pdf_path: Path to searchable PDF.

    Returns:
        Tuple of (is_equal, message).
    """
    with tempfile.TemporaryDirectory(prefix="pandashot_t03b_rnd_") as tmp_name:
        no_text = Path(tmp_name) / "notext.pdf"
        strip_text_layer(pdf_path, no_text)
        im_with = render_pdf_rgb(pdf_path, scale=1.0)
        im_without = render_pdf_rgb(no_text, scale=1.0)
        if im_with.size != im_without.size:
            return False, f"Size mismatch: {im_with.size} vs {im_without.size}"
        if im_with.tobytes() != im_without.tobytes():
            return False, "Rendering differed between searchable and image-only PDF"
    return True, f"0 pixel diffs ({im_with.width}x{im_with.height})"


def extract_pdf_word_boxes(pdf_path: Path) -> tuple[str, list[tuple[str, tuple[float, float, float, float]]]]:
    """Extract full text and per-word bounding boxes from page 0 using pypdfium2.

    Args:
        pdf_path: PDF path.

    Returns:
        Tuple of (full_nfc_text, list of (word_text, (l, b, r, t))).
    """
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        page = doc[0]
        tp = page.get_textpage()
        full_text = unicodedata.normalize("NFC", tp.get_text_range())
        n_chars = tp.count_chars()
        words: list[tuple[str, tuple[float, float, float, float]]] = []
        cur_chars: list[str] = []
        cur_boxes: list[tuple[float, float, float, float]] = []

        def flush() -> None:
            if cur_chars and cur_boxes:
                word = unicodedata.normalize("NFC", "".join(cur_chars))
                left = min(b[0] for b in cur_boxes)
                bottom = min(b[1] for b in cur_boxes)
                right = max(b[2] for b in cur_boxes)
                top = max(b[3] for b in cur_boxes)
                words.append((word, (left, bottom, right, top)))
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
) -> tuple[bool, str]:
    """Verify PDF text contains all OCR words & Turkish chars, boxes within 1 pt.

    Args:
        pdf_path: Searchable PDF path.
        ocr_words: Words returned by Tesseract OCR engine.
        page_h_pt: PDF page height in points.
        scale: Source image scale factor.

    Returns:
        Tuple of (is_valid, message).
    """
    full_text, pdf_words = extract_pdf_word_boxes(pdf_path)
    missing_tr = [ch for ch in TURKISH_REQUIRED if ch not in full_text]
    if missing_tr:
        return False, f"Missing Turkish characters in PDF text: {missing_tr}"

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
        if best_err > max_err:
            max_err = best_err
        if best_err > 1.0:
            return (
                False,
                f"Word '{txt}' box error {best_err:.3f} pt > 1.0 pt "
                f"(exp=({ex_l:.2f},{ex_b:.2f},{ex_r:.2f},{ex_t:.2f}), "
                f"got={pdf_words[best_idx][1]})",
            )

    if missing_words:
        return False, f"Missing OCR words in PDF: {missing_words[:10]}"
    return True, f"{len(ocr_words)} words verified, max_box_err={max_err:.3f} pt"


def check_highlight_height(pdf_path: Path, min_height_pt: float = 3.0) -> tuple[bool, str]:
    """Check that PDFium (Chrome) gives every word a highlight with height, not a flat line."""
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        textpage = pdf[0].get_textpage()
        words = [w for w in re.findall(r"\w+", textpage.get_text_range()) if len(w) >= 4]
        if not words:
            return False, "no words to search for"
        for word in words:
            match = textpage.search(word, match_case=True).get_next()
            if match is None:
                return False, f"{word!r} not found by search"
            rects = [textpage.get_rect(i) for i in range(textpage.count_rects(*match))]
            height = max((top - bottom for _, bottom, _, top in rects), default=0.0)
            if height < min_height_pt:
                return False, f"highlight of {word!r} is only {height:.1f} pt high"
        return True, f"{len(words)} words searched, all highlights at least {min_height_pt:.0f} pt high"
    finally:
        pdf.close()


def check_pdfkit_turkish(pdf_path: Path) -> None:
    """Spot-check Apple PDFKit text extraction includes Turkish letters."""
    swift_code = (
        "import Foundation\n"
        "import PDFKit\n"
        "guard let doc = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1])) else { exit(1) }\n"
        "print(doc.string ?? \"\")\n"
    )
    proc = subprocess.run(
        ["/usr/bin/swift", "-", str(pdf_path)],
        input=swift_code,
        check=True,
        capture_output=True,
        text=True,
    )
    txt = unicodedata.normalize("NFC", proc.stdout)
    missing = [ch for ch in TURKISH_REQUIRED if ch not in txt]
    if missing:
        raise RuntimeError(f"Apple PDFKit missed Turkish chars: {missing}")
    print("Apple PDFKit Turkish spot-check PASS.")


def run_negative_self_tests(valid_pdf: Path, ocr_words: list[dict[str, object]], page_h_pt: float, scale: float) -> None:
    """Prove checks reject visible 0 Tr text and shifted word boxes."""
    with tempfile.TemporaryDirectory(prefix="pandashot_t03b_neg_") as tmp_name:
        tmp = Path(tmp_name)

        # 1. Visible 0 Tr fails both Tr check and pixel-diff check.
        vis_pdf = tmp / "visible.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            page = pdf.pages[0]
            content = bytes(page.Contents.read_bytes()).replace(b"3 Tr", b"0 Tr")
            page.Contents = pdf.make_stream(content)
            pdf.save(vis_pdf)
        ok_tr, _ = check_invisible_mode(vis_pdf)
        if ok_tr:
            raise RuntimeError("Negative test accepted 0 Tr mode.")

        # 2. Shifted OCR word box fails 1 pt tolerance check.
        shifted = [dict(w) for w in ocr_words]
        shifted[0]["left_px"] = int(shifted[0]["left_px"]) + 40
        ok_box, _ = check_text_and_boxes(valid_pdf, shifted, page_h_pt, scale)
        if ok_box:
            raise RuntimeError("Negative test accepted shifted word box.")

    print("Negative self-tests PASS: rejected 0 Tr mode and shifted word box.")


def run_fallback_tests(app_path: Path, png_path: Path, src_rgb: Image.Image, icc: bytes) -> None:
    """Verify valid image-only PDF is still saved on missing tessdata and 20 s timeout."""
    # 1. Missing tessdata
    with tempfile.TemporaryDirectory(prefix="pandashot_t03b_nodata_") as tmp_name:
        tmp_app = Path(tmp_name) / app_path.name
        shutil.copytree(app_path, tmp_app, symlinks=True)
        shutil.rmtree(tmp_app / "Contents" / "Resources" / "tessdata")
        out_dir = Path(tmp_name) / "out"
        status_file = Path(tmp_name) / "status.json"
        proc = subprocess.run(
            [
                str(get_app_binary(tmp_app)),
                "--image",
                str(png_path),
                "--scale",
                "2",
                "--out",
                str(out_dir),
                "--title",
                "NoTessdata",
                "--status-file",
                str(status_file),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Missing-tessdata fallback exited {proc.returncode}")
        st = json.loads(status_file.read_text(encoding="utf-8"))
        if not st.get("ocr_warning"):
            raise RuntimeError("Missing-tessdata fallback emitted no ocr_warning")
        ok_pdf, msg = t02_pdf.verify_pdf_exact(Path(st["pdf_path"]), src_rgb, icc, 2.0)
        if not ok_pdf:
            raise RuntimeError(f"Missing-tessdata PDF invalid: {msg}")
        print(f"Missing-tessdata fallback PASS: {msg}, warning='{st['ocr_warning']}'")

    # 2. Forced 20 s hang
    with tempfile.TemporaryDirectory(prefix="pandashot_t03b_hang_") as tmp_name:
        tmp_app = Path(tmp_name) / app_path.name
        shutil.copytree(app_path, tmp_app, symlinks=True)
        tess_path = tmp_app / "Contents" / "MacOS" / "tesseract"
        pid_file = Path(tmp_name) / "hang.pid"
        tess_path.write_text(
            f"#!/bin/sh\necho $$ > '{pid_file}'\nexec /bin/sleep 120\n",
            encoding="utf-8",
        )
        tess_path.chmod(0o755)
        out_dir = Path(tmp_name) / "out"
        status_file = Path(tmp_name) / "status.json"
        t0 = time.monotonic()
        proc = subprocess.run(
            [
                str(get_app_binary(tmp_app)),
                "--image",
                str(png_path),
                "--scale",
                "2",
                "--out",
                str(out_dir),
                "--title",
                "TimeoutFallback",
                "--status-file",
                str(status_file),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=35,
        )
        elapsed = time.monotonic() - t0
        if proc.returncode != 0:
            raise RuntimeError(f"Timeout fallback exited {proc.returncode}")
        if not (19.0 <= elapsed <= 26.0):
            raise RuntimeError(f"Timeout fallback took {elapsed:.2f}s (expected ~20s)")
        hung_pid = int(pid_file.read_text(encoding="utf-8").strip())
        time.sleep(0.2)
        try:
            os.kill(hung_pid, 0)
            raise RuntimeError(f"Hung PID {hung_pid} survived timeout!")
        except ProcessLookupError:
            pass
        st = json.loads(status_file.read_text(encoding="utf-8"))
        if not st.get("ocr_warning"):
            raise RuntimeError("Timeout fallback emitted no ocr_warning")
        ok_pdf, msg = t02_pdf.verify_pdf_exact(Path(st["pdf_path"]), src_rgb, icc, 2.0)
        if not ok_pdf:
            raise RuntimeError(f"Timeout fallback PDF invalid: {msg}")
        print(
            f"Timeout fallback PASS ({elapsed:.2f}s, PID {hung_pid} gone): "
            f"{msg}, warning='{st['ocr_warning']}'"
        )


def main() -> int:
    """Run all T03b checks."""
    print("=== T03b: Searchable PDF text layer verification ===")
    app_path = get_app_path()
    bin_path = get_app_binary(app_path)
    with tempfile.TemporaryDirectory(prefix="pandashot_t03b_") as tmp_name:
        tmp = Path(tmp_name)
        png_path = tmp / "searchable.png"
        icc = render_test_image(png_path)
        with Image.open(png_path) as im:
            src_rgb = im.convert("RGB")

        ocr_proc = subprocess.run(
            [str(bin_path), "--ocr-only", "--image", str(png_path), "--scale", "2"],
            check=True,
            capture_output=True,
            text=True,
        )
        ocr_words = json.loads(ocr_proc.stdout)["words"]
        if not ocr_words:
            raise RuntimeError("OCR returned zero words on test fixture.")

        out_dir = tmp / "out"
        status_file = tmp / "status.json"
        subprocess.run(
            [
                str(bin_path),
                "--image",
                str(png_path),
                "--scale",
                "2",
                "--out",
                str(out_dir),
                "--title",
                "Searchable",
                "--status-file",
                str(status_file),
            ],
            check=True,
        )
        st = json.loads(status_file.read_text(encoding="utf-8"))
        pdf_path = Path(st["pdf_path"])
        page_h_pt = src_rgb.height / 2.0

        ok_t02, msg_t02 = t02_pdf.verify_pdf_exact(pdf_path, src_rgb, icc, 2.0)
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
        print(f"Render equality (with vs without text) PASS: {msg_rnd}")

        ok_box, msg_box = check_text_and_boxes(pdf_path, ocr_words, page_h_pt, 2.0)
        if not ok_box:
            raise RuntimeError(msg_box)
        print(f"Text & boxes PASS: {msg_box}")

        ok_hl, msg_hl = check_highlight_height(pdf_path)
        if not ok_hl:
            raise RuntimeError(msg_hl)
        print(f"Highlight height PASS: {msg_hl}")

        check_pdfkit_turkish(pdf_path)
        run_negative_self_tests(pdf_path, ocr_words, page_h_pt, 2.0)
        run_fallback_tests(app_path, png_path, src_rgb, icc)

    print("PASS: T03b searchable PDF checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
