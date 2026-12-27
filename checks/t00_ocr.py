"""T00(d) OCR benchmark generating invented English and Turkish 3024x1964 screens."""

from __future__ import annotations

import difflib
import json
from pathlib import Path
import subprocess
import sys
import time
import unicodedata

from PIL import Image, ImageDraw, ImageFont, ImageOps

IMAGE_WIDTH = 3024
IMAGE_HEIGHT = 1964
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
TURKISH_REQUIRED_CHARS = "çğıİöşü"

ENGLISH_PARAGRAPHS: list[str] = [
    (
        "Morning field notes from the harbor weather station describe steady "
        "western breezes, clear visibility across the outer channel, and calm "
        "water near the stone breakwater. Volunteers checked three brass "
        "barometers before sunrise, recorded every dial reading inside the "
        "paper ledger, and hung fresh signal flags along the timber mast."
    ),
    (
        "Inside the community library, readers arranged cedar shelves by topic "
        "and repaired torn cloth bindings with linen tape. Afternoon lectures "
        "covered practical carpentry, botanical illustration, local bridge "
        "engineering, and careful archival photography for fragile historical "
        "postcards donated by retired teachers from the northern valley."
    ),
    (
        "A small bicycle workshop opened beside the railway market on Tuesday. "
        "Mechanics trued aluminum wheels, replaced worn brake cables, greased "
        "sealed bearings, and tested bright dynamo lamps down the brick alley "
        "before handing each commuter a simple receipt printed on recycled "
        "cream cardstock with numbered service dates and tire pressure guides."
    ),
    (
        "During the winter baking class, apprentices measured rye flour, warm "
        "spring water, toasted fennel seeds, and coarse sea salt on mechanical "
        "kitchen scales. Loaves rested under damp cotton towels for four hours "
        "until the dough rose evenly and baked inside the brick oven to a deep "
        "chestnut crust with fragrant steam rising near the open courtyard door."
    ),
    (
        "Engineers inspecting the hillside reservoir logged valve torque, pipe "
        "thickness, spillway depth, and concrete drainage joints after heavy "
        "autumn rainfall. Every report paired crisp diagrams with exact clock "
        "timestamps, numbered photographs, and plain maintenance schedules so "
        "next season crews could trace previous repairs without guessing."
    ),
]

TURKISH_PARAGRAPHS: list[str] = [
    (
        "Sabah saatlerinde sahil gözlem istasyonundan gönderilen ölçümlerde "
        "hafif batı rüzgârı, berrak görüş mesafesi ve liman içinde sakin "
        "dalgalar kaydedildi. Görevliler gün doğmadan önce üç pirinç barometre "
        "kontrol etti, değerleri deftere işledi ve ahşap direğe yeni işaret "
        "bayrakları çekerek balıkçı teknelerine düzenli bilgi aktardı."
    ),
    (
        "Mahalle kütüphanesinde çalışan gönüllüler ceviz rafları konularına "
        "göre yeniden düzenledi, yıpranmış bez ciltleri keten şeritlerle "
        "onardı. Öğleden sonraki söyleşilerde ahşap işçiliği, bitki çizimi, "
        "eski taş köprü mühendisliği ve kuzey vadisinden bağışlanan fotoğraflar "
        "için güvenli arşivleme yöntemleri ayrıntılı biçimde anlatıldı."
    ),
    (
        "Demiryolu çarşısının yanındaki küçük bisiklet atölyesi salı günü "
        "açıldı. Ustalar jant ayarlarını düzeltti, aşınmış fren tellerini "
        "değiştirdi, rulmanları yağladı ve güçlü dinamo lambalarını tuğla "
        "sokakta denedi. Her sürücüye geri dönüşümlü kâğıda basılan tarihli "
        "bakım fişi ve doğru lastik basıncı çizelgesi verildi."
    ),
    (
        "Kış ekmeği atölyesinde çıraklar çavdar ununu, ılık kaynak suyunu, "
        "kavrulmuş rezene tohumlarını ve iri deniz tuzunu eski terazilerde "
        "tarttı. Hamurlar nemli pamuk bezlerin altında dört saat dinlendikten "
        "sonra taş fırında kabuğu iyice kızarıncaya kadar pişirildi; avluya "
        "yayılan sıcak buhar ve çavdar kokusu sokağı sardı."
    ),
    (
        "İçme suyu deposunu inceleyen mühendisler şiddetli sonbahar yağışından "
        "sonra vana basıncını, boru kalınlığını, savak yüksekliğini ve beton "
        "drenaj kanallarını ölçtü. İşlenmiş her raporda net çizimler, doğru "
        "saat damgaları, numaralı görüntüler ve açık bakım takvimi yer aldı; "
        "böylece kış ekipleri önceki onarımları kolayca takip etti."
    ),
]


def normalize_word(token: str) -> str:
    """Normalize a word to NFC with only alphanumeric characters kept.

    Args:
        token: Raw token string from ground truth or OCR output.

    Returns:
        Case-sensitive NFC string containing only letters and digits.
    """
    nfc = unicodedata.normalize("NFC", token)
    return "".join(ch for ch in nfc if ch.isalnum())


def tokenize_text(text: str) -> list[str]:
    """Split text into normalized non-empty words.

    Args:
        text: Input prose string.

    Returns:
        List of normalized word tokens.
    """
    words: list[str] = []
    for raw in text.split():
        cleaned = normalize_word(raw)
        if cleaned:
            words.append(cleaned)
    return words


def wrap_paragraph(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Wrap a paragraph so each rendered line fits within max_width pixels.

    Args:
        draw: Pillow ImageDraw instance used for text measurement.
        text: Paragraph string to wrap.
        font: Loaded TrueType font.
        max_width: Maximum line width in pixels.

    Returns:
        List of wrapped line strings.
    """
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_screen(
    out_path: Path,
    bg_color: tuple[int, int, int],
    fg_color: tuple[int, int, int],
) -> tuple[list[str], list[str]]:
    """Render an invented 3024x1964 English and Turkish text screen.

    Args:
        out_path: Destination PNG file path.
        bg_color: RGB background color tuple.
        fg_color: RGB foreground text color tuple.

    Returns:
        Tuple of (english_words, turkish_words) expected from the image.
    """
    image = Image.new("RGB", (IMAGE_WIDTH, IMAGE_HEIGHT), bg_color)
    draw = ImageDraw.Draw(image)

    title_font = ImageFont.truetype(FONT_PATH, 36)
    body_font = ImageFont.truetype(FONT_PATH, 28)
    small_font = ImageFont.truetype(FONT_PATH, 24)

    left_x = 120
    col_width = 1320
    right_x = 1580

    english_heading = "English Field Report and Workshop Notes"
    turkish_heading = "Türkçe Gözlem Raporu ve İnceleme Notları"
    turkish_charset_line = (
        "Türkçe özel harfler: ç ğ ı İ ö ş ü Ç Ğ Ö Ş Ü ve örnekler: "
        "çiçek dağlık ışık İstanbul özgür şehir üzüm"
    )

    draw.text((left_x, 96), english_heading, font=title_font, fill=fg_color)
    draw.text((right_x, 96), turkish_heading, font=title_font, fill=fg_color)

    eng_expected = tokenize_text(english_heading)
    tur_expected = tokenize_text(turkish_heading)

    y_left = 180
    for idx, para in enumerate(ENGLISH_PARAGRAPHS):
        font = small_font if idx == len(ENGLISH_PARAGRAPHS) - 1 else body_font
        line_step = 40 if font is small_font else 46
        for line in wrap_paragraph(draw, para, font, col_width):
            draw.text((left_x, y_left), line, font=font, fill=fg_color)
            y_left += line_step
        y_left += 26
        eng_expected.extend(tokenize_text(para))

    y_right = 180
    for idx, para in enumerate(TURKISH_PARAGRAPHS):
        font = small_font if idx == len(TURKISH_PARAGRAPHS) - 1 else body_font
        line_step = 40 if font is small_font else 46
        for line in wrap_paragraph(draw, para, font, col_width):
            draw.text((right_x, y_right), line, font=font, fill=fg_color)
            y_right += line_step
        y_right += 26
        tur_expected.extend(tokenize_text(para))

    for line in wrap_paragraph(draw, turkish_charset_line, body_font, col_width):
        draw.text((right_x, y_right), line, font=body_font, fill=fg_color)
        y_right += 46
    tur_expected.extend(tokenize_text(turkish_charset_line))

    if y_left > IMAGE_HEIGHT - 80 or y_right > IMAGE_HEIGHT - 80:
        raise RuntimeError(
            f"Rendered text exceeded canvas bounds: left={y_left}, right={y_right}"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path, format="PNG")
    return eng_expected, tur_expected


def parse_tsv_words(tsv_output: str) -> list[str]:
    """Extract normalized word tokens from Tesseract TSV output.

    Args:
        tsv_output: Standard output returned by tesseract TSV mode.

    Returns:
        List of normalized non-empty word tokens in reading order.
    """
    words: list[str] = []
    lines = tsv_output.splitlines()
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) < 12:
            continue
        if parts[0] != "5":
            continue
        cleaned = normalize_word(parts[11])
        if cleaned:
            words.append(cleaned)
    return words


def score_words(expected: list[str], actual: list[str]) -> tuple[int, int, float]:
    """Compute case-sensitive NFC word match rate via SequenceMatcher.

    Args:
        expected: Ground-truth normalized word list.
        actual: Recognized normalized word list.

    Returns:
        Tuple of (matched_count, total_expected, percentage).
    """
    matcher = difflib.SequenceMatcher(None, expected, actual, autojunk=False)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    total = len(expected)
    pct = (matched / total * 100.0) if total else 0.0
    return matched, total, pct


def split_tsv_by_column(
    tsv_output: str, mid_x: int = 1520
) -> tuple[list[str], list[str]]:
    """Split Tesseract TSV word tokens into left (English) and right (Turkish).

    Args:
        tsv_output: Standard output returned by tesseract TSV mode.
        mid_x: Pixel x-coordinate separating left and right columns.

    Returns:
        Tuple of (left_column_words, right_column_words).
    """
    left_words: list[str] = []
    right_words: list[str] = []
    for line in tsv_output.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 12 or parts[0] != "5":
            continue
        cleaned = normalize_word(parts[11])
        if not cleaned:
            continue
        x_pos = int(parts[6])
        if x_pos < mid_x:
            left_words.append(cleaned)
        else:
            right_words.append(cleaned)
    return left_words, right_words


def run_negative_self_test() -> None:
    """Confirm the word scorer rejects deliberately corrupted OCR output."""
    sample = ["hello", "world", "İstanbul", "çiçek", "dağlık", "şehir", "güneş"]
    wrong = ["hxllo", "wxrlz", "Istanbul", "cicek", "daglik", "sehir", "gunes"]
    _, _, pct = score_words(sample, wrong)
    if pct >= 95.0:
        raise RuntimeError(f"Negative self-test failed: wrong output scored {pct:.2f}%")
    print(f"Negative self-test PASS: corrupted OCR scored {pct:.2f}% (< 95%).")


def run_tesseract_case(
    tesseract_bin: Path,
    tessdata_dir: Path,
    image_path: Path,
    invert: bool,
    use_rosetta: bool,
    eng_expected: list[str],
    tur_expected: list[str],
    work_dir: Path,
    label: str,
) -> dict[str, object]:
    """Execute one Tesseract benchmark case and compute accuracy metrics.

    Args:
        tesseract_bin: Path to the universal tesseract binary.
        tessdata_dir: Directory containing eng.traineddata and tur.traineddata.
        image_path: Source PNG image path.
        invert: Whether to invert RGB colors before recognition.
        use_rosetta: Whether to invoke the x86_64 slice via arch -x86_64.
        eng_expected: Ground-truth normalized English words.
        tur_expected: Ground-truth normalized Turkish words.
        work_dir: Directory for temporary inverted PNGs.
        label: Human-readable case label.

    Returns:
        Dictionary holding timing, accuracy, and Turkish character metrics.
    """
    invert_seconds = 0.0
    input_path = image_path
    if invert:
        t_inv_start = time.perf_counter()
        with Image.open(image_path) as img:
            inverted = ImageOps.invert(img.convert("RGB"))
            input_path = work_dir / f"{image_path.stem}_inverted.png"
            inverted.save(input_path, format="PNG")
        invert_seconds = time.perf_counter() - t_inv_start

    cmd: list[str] = []
    if use_rosetta:
        cmd.extend(["arch", "-x86_64"])
    cmd.extend(
        [
            str(tesseract_bin),
            str(input_path),
            "stdout",
            "--tessdata-dir",
            str(tessdata_dir),
            "-l",
            "eng+tur",
            "--oem",
            "1",
            "--psm",
            "3",
            "--dpi",
            "144",
            "tsv",
        ]
    )

    t_ocr_start = time.perf_counter()
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
    ocr_seconds = time.perf_counter() - t_ocr_start
    if proc.returncode != 0:
        raise RuntimeError(
            f"Tesseract failed ({label}, rc={proc.returncode}): {proc.stderr.strip()}"
        )
    if not proc.stdout.startswith("level\tpage_num\t"):
        raise RuntimeError(
            f"Tesseract did not emit TSV ({label}): stderr={proc.stderr.strip()!r}, "
            f"stdout_head={proc.stdout[:120]!r}"
        )

    left_words, right_words = split_tsv_by_column(proc.stdout)
    all_actual = parse_tsv_words(proc.stdout)
    if not all_actual:
        raise RuntimeError(f"Tesseract returned 0 recognized words ({label}).")
    all_expected = eng_expected + tur_expected

    eng_match, eng_total, eng_pct = score_words(eng_expected, left_words)
    tur_match, tur_total, tur_pct = score_words(tur_expected, right_words)
    # Match combined accuracy by summing independent column matches so column
    # ordering differences cannot artificially penalize or inflate results.
    comb_match = eng_match + tur_match
    comb_total = eng_total + tur_total
    comb_pct = (comb_match / comb_total * 100.0) if comb_total else 0.0

    tur_joined = "".join(right_words)
    all_joined = "".join(all_actual)
    present_chars = [ch for ch in TURKISH_REQUIRED_CHARS if ch in tur_joined]
    missing_chars = [ch for ch in TURKISH_REQUIRED_CHARS if ch not in tur_joined]
    total_seconds = invert_seconds + ocr_seconds

    flags: list[str] = []
    if comb_pct < 95.0 or eng_pct < 95.0 or tur_pct < 95.0:
        flags.append("BELOW_95_PERCENT")
    if total_seconds > 20.0:
        flags.append("OVER_20_SECONDS")
    if missing_chars:
        flags.append(f"MISSING_TR_CHARS:{''.join(missing_chars)}")

    return {
        "label": label,
        "arch": "x86_64 (Rosetta)" if use_rosetta else "arm64 (native)",
        "style": "light-on-dark (inverted)" if invert else "dark-on-light",
        "eng_matched": eng_match,
        "eng_total": eng_total,
        "eng_accuracy_pct": round(eng_pct, 2),
        "tur_matched": tur_match,
        "tur_total": tur_total,
        "tur_accuracy_pct": round(tur_pct, 2),
        "combined_matched": comb_match,
        "combined_total": comb_total,
        "combined_accuracy_pct": round(comb_pct, 2),
        "recognized_word_count": len(all_actual),
        "expected_word_count": len(all_expected),
        "turkish_chars_present": "".join(present_chars),
        "turkish_chars_missing": "".join(missing_chars),
        "turkish_chars_any_col_ok": all(
            ch in all_joined for ch in TURKISH_REQUIRED_CHARS
        ),
        "invert_seconds": round(invert_seconds, 3),
        "ocr_seconds": round(ocr_seconds, 3),
        "total_seconds": round(total_seconds, 3),
        "flags": flags,
    }


def main() -> int:
    """Generate test screens, run all 4 OCR benchmark cases, and save JSON."""
    repo_root = Path(__file__).resolve().parent.parent
    tess_bin = repo_root / "spike" / "tesseract-out" / "bin" / "tesseract"
    tessdata_dir = repo_root / "spike" / "tesseract-out" / "tessdata"
    out_dir = repo_root / "spike" / "ocr-trial" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not tess_bin.is_file():
        print(f"FAIL: Missing tesseract binary at {tess_bin}", file=sys.stderr)
        return 1
    for lang in ("eng.traineddata", "tur.traineddata"):
        if not (tessdata_dir / lang).is_file():
            print(f"FAIL: Missing traineddata {tessdata_dir / lang}", file=sys.stderr)
            return 1

    run_negative_self_test()

    light_img = out_dir / "screen_dark_on_light.png"
    dark_img = out_dir / "screen_light_on_dark.png"
    eng_words, tur_words = render_screen(light_img, (255, 255, 255), (17, 17, 17))
    eng_dark, tur_dark = render_screen(dark_img, (28, 28, 30), (242, 242, 242))
    assert eng_words == eng_dark and tur_words == tur_dark

    if len(eng_words) < 200 or len(tur_words) < 200:
        raise RuntimeError(
            f"Expected >= 200 words per language, got eng={len(eng_words)}, "
            f"tur={len(tur_words)}"
        )
    print(
        f"Generated 3024x1964 invented screens: "
        f"{len(eng_words)} English words, {len(tur_words)} Turkish words."
    )

    cases = [
        ("Dark-on-light (native arm64)", light_img, False, False),
        ("Dark-on-light (Rosetta x86_64)", light_img, False, True),
        ("Light-on-dark inverted (native arm64)", dark_img, True, False),
        ("Light-on-dark inverted (Rosetta x86_64)", dark_img, True, True),
    ]

    results: list[dict[str, object]] = []
    for label, img_path, invert, use_rosetta in cases:
        metric = run_tesseract_case(
            tesseract_bin=tess_bin,
            tessdata_dir=tessdata_dir,
            image_path=img_path,
            invert=invert,
            use_rosetta=use_rosetta,
            eng_expected=eng_words,
            tur_expected=tur_words,
            work_dir=out_dir,
            label=label,
        )
        results.append(metric)
        flag_str = f" [{', '.join(metric['flags'])}]" if metric["flags"] else ""
        print(
            f"- {label}: "
            f"ENG {metric['eng_matched']}/{metric['eng_total']} "
            f"({metric['eng_accuracy_pct']:.2f}%), "
            f"TUR {metric['tur_matched']}/{metric['tur_total']} "
            f"({metric['tur_accuracy_pct']:.2f}%), "
            f"ALL {metric['combined_accuracy_pct']:.2f}%, "
            f"time {metric['total_seconds']:.3f}s "
            f"(ocr {metric['ocr_seconds']:.3f}s, inv {metric['invert_seconds']:.3f}s), "
            f"TR chars '{metric['turkish_chars_present']}'{flag_str}"
        )

    metrics_path = out_dir / "metrics.json"
    metrics_path.write_text(
        json.dumps(
            {
                "image_size": [IMAGE_WIDTH, IMAGE_HEIGHT],
                "font": FONT_PATH,
                "english_word_count": len(eng_words),
                "turkish_word_count": len(tur_words),
                "total_word_count": len(eng_words) + len(tur_words),
                "cases": results,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Saved metrics to {metrics_path}")
    print("PASS: T00(d) OCR benchmark completed (measurements recorded).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
