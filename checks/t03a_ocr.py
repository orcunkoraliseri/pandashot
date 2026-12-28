"""T03a verification: bundled universal Tesseract OCR engine, boxes, timeout."""

from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata

from PIL import Image, ImageDraw, ImageFont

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
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
TURKISH_REQUIRED = "çğıİöşü"
FRENCH_REQUIRED = "éèêàçùôîœ"

EN_BANK = [
    "window", "capture", "document", "accurate", "screen", "border", "pixels",
    "profile", "archive", "reading", "search", "layout", "render", "output",
    "quality", "folder", "naming", "safety", "device", "local", "engine",
    "format", "metric", "report", "signal", "margin", "header", "footer",
    "system", "manual", "corner", "shadow", "bright", "smooth", "vector",
    "sharp", "sample", "verify", "bridge", "kernel", "memory", "thread",
    "object", "module", "packet", "filter", "stream", "timing", "result",
    "table", "column", "phrase", "letter", "symbol", "accent", "garden",
    "market", "travel", "winter", "summer", "morning", "evening", "pencil",
    "planet", "silver", "copper", "bridge", "harbor", "forest", "stream",
]

TR_BANK = [
    "çalışma", "dağıtım", "ışık", "İstanbul", "örnek", "şeffaf", "üretim",
    "güneş", "öğrenci", "ağaç", "bilgisayar", "ekran", "görsel", "kalite",
    "dosya", "klasör", "yazılım", "sistem", "güvenli", "başarılı", "hızlı",
    "ölçüm", "sonuç", "doğru", "kelime", "satır", "başlık", "içerik",
    "sayfa", "renk", "profil", "çerçeve", "alan", "belge", "arama",
    "metin", "karakter", "şekil", "nokta", "düzey", "işlem", "bellek",
    "zaman", "süreç", "bağlantı", "kontrol", "doğrulama", "özellik",
    "görüntü", "pencere", "kayıt", "düzen", "kitaplık", "araç", "seçenek",
    "yakalama", "çıktı", "açılış", "kapanış", "çözünürlük",
]

FR_BANK = [
    "café", "résumé", "élève", "château", "français", "cœur", "où", "hôte",
    "îlot", "maître", "chaîne", "boîte", "fenêtre", "capture", "écran", "dossier",
    "fichier", "paramètre", "raccourci", "enregistrer", "aperçu", "copier", "supprimer", "renommer",
    "mémoire", "qualité", "précis", "modèle", "système", "réseau", "sécurité",
    "légende", "numéro", "général", "spécial", "région", "départ", "arrivée",
    "voyage", "billet", "hôtel", "gare", "matin", "soirée", "jardin",
    "forêt", "rivière", "lumière", "ombre", "étoile", "nuage", "soleil",
    "façade", "leçon", "garçon", "reçu", "déjà", "voilà", "après",
    "très", "près", "même", "tête", "fête", "être", "contrôle", "côté",
]


def get_app_path() -> Path:
    """Return target PandaShot.app path from PANDASHOT_APP or default build output.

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


def normalize_word(text: str) -> str:
    """Normalize a word to NFC letters and digits, case-sensitive.

    Args:
        text: Raw word string.

    Returns:
        Filtered NFC string.
    """
    nfc = unicodedata.normalize("NFC", text)
    return "".join(ch for ch in nfc if ch.isalnum())


def render_asymmetric_fixture(
    path: Path,
    words_pool: list[str],
    required_words: list[str],
    dark_on_light: bool,
    width: int,
    height: int,
    num_lines: int,
    words_per_line: int,
    rng: random.Random,
) -> tuple[list[tuple[str, float, float, float, float]], float]:
    """Generate a fresh asymmetric multi-line PNG and return exact word boxes.

    Args:
        path: Output PNG file path.
        words_pool: Vocabulary list to sample from.
        required_words: Words guaranteed to appear.
        dark_on_light: True for black text on white; False for white on dark.
        width: Image width in pixels.
        height: Image height in pixels.
        num_lines: Number of text lines.
        words_per_line: Words per line.
        rng: Random generator.

    Returns:
        Tuple of (list of (word, cx, cy, h, line_h), median_line_height).
    """
    bg = (255, 255, 255) if dark_on_light else (22, 26, 34)
    fg = (12, 12, 12) if dark_on_light else (244, 246, 250)
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    total_needed = num_lines * words_per_line
    chosen = list(required_words)
    while len(chosen) < total_needed:
        chosen.append(rng.choice(words_pool))
    chosen = chosen[:total_needed]
    rng.shuffle(chosen)

    expected: list[tuple[str, float, float, float, float]] = []
    y_cursor = 70
    line_heights: list[float] = []
    word_idx = 0
    for line_no in range(num_lines):
        # 12..16 pt at 2x = 24..32 px.
        font_px = rng.choice([24, 26, 28, 30, 32])
        font = ImageFont.truetype(FONT_PATH, font_px)
        line_h = float(font_px) * 1.4
        line_heights.append(line_h)
        # Deliberately asymmetric horizontal offsets per line.
        x_cursor = 80 + ((line_no * 97) % 360)
        for _ in range(words_per_line):
            word = chosen[word_idx]
            word_idx += 1
            bbox = draw.textbbox((x_cursor, y_cursor), word, font=font)
            w_px = bbox[2] - bbox[0]
            if bbox[2] > width - 60:
                break
            draw.text((x_cursor, y_cursor), word, font=font, fill=fg)
            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0
            expected.append((normalize_word(word), cx, cy, float(bbox[3] - bbox[1]), line_h))
            x_cursor += w_px + max(18, int(font_px * 0.7))
        y_cursor += int(font_px * 2.2)
        if y_cursor + 60 > height:
            break

    img.save(path, format="PNG")
    med_lh = sorted(line_heights)[len(line_heights) // 2] if line_heights else 36.0
    return expected, med_lh


def evaluate_ocr(
    expected: list[tuple[str, float, float, float, float]],
    actual_words: list[dict[str, object]],
) -> tuple[float, float, str]:
    """Compute NFC word accuracy and box-center proximity accuracy.

    Args:
        expected: Ground-truth (norm_word, cx, cy, h, line_h).
        actual_words: Parsed OCR word dicts.

    Returns:
        Tuple of (word_accuracy, box_accuracy, combined_text).
    """
    actual_norm: list[tuple[str, float, float]] = []
    combined_parts: list[str] = []
    for item in actual_words:
        raw = str(item["text"])
        combined_parts.append(unicodedata.normalize("NFC", raw))
        norm = normalize_word(raw)
        if norm:
            cx = float(item["left_px"]) + float(item["width_px"]) / 2.0
            cy = float(item["top_px"]) + float(item["height_px"]) / 2.0
            actual_norm.append((norm, cx, cy))

    # Match identical (expected, actual) word pairs by global smallest distance first,
    # so one misread duplicate cannot cascade and steal another occurrence's box.
    candidates: list[tuple[float, int, int]] = []
    for e_idx, (exp_word, exp_cx, exp_cy, _exp_h, _line_h) in enumerate(expected):
        for a_idx, (a_word, a_cx, a_cy) in enumerate(actual_norm):
            if a_word == exp_word:
                dist = ((a_cx - exp_cx) ** 2 + (a_cy - exp_cy) ** 2) ** 0.5
                candidates.append((dist, e_idx, a_idx))
    candidates.sort(key=lambda item: item[0])

    used_exp = [False] * len(expected)
    used_act = [False] * len(actual_norm)
    matched_words = 0
    matched_boxes = 0
    for dist, e_idx, a_idx in candidates:
        if used_exp[e_idx] or used_act[a_idx]:
            continue
        used_exp[e_idx] = True
        used_act[a_idx] = True
        matched_words += 1
        if dist <= 0.5 * expected[e_idx][4]:
            matched_boxes += 1

    total = max(1, len(expected))
    return matched_words / total, matched_boxes / total, " ".join(combined_parts)


def run_ocr_cli(
    bin_path: Path, png_path: Path, scale: float, via_rosetta: bool, lang: str | None = None
) -> dict[str, object]:
    """Run pandashot --ocr-only natively or through Rosetta.

    Args:
        bin_path: Path to pandashot executable.
        png_path: Path to PNG image.
        scale: Backing scale factor.
        via_rosetta: True to execute under `arch -x86_64`.
        lang: Optional OCR priority language (`en`, `tr`, `fr`).

    Returns:
        Parsed JSON result dict.
    """
    cmd = [
        str(bin_path),
        "--ocr-only",
        "--image",
        str(png_path),
        "--scale",
        str(scale),
    ]
    if lang:
        cmd.extend(["--lang", lang])
    if via_rosetta:
        cmd = ["/usr/bin/arch", "-x86_64"] + cmd
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
    return json.loads(proc.stdout)


def check_macho_bundle(app_path: Path) -> None:
    """Verify every Mach-O binary/dylib in app_path is universal, minos 13.0, clean.

    Args:
        app_path: Path to `.app` bundle.
    """
    checked = 0
    for item in app_path.rglob("*"):
        if not item.is_file() or item.is_symlink():
            continue
        ftype = subprocess.check_output(
            ["/usr/bin/file", "-b", str(item)], text=True
        ).strip()
        if "Mach-O" not in ftype:
            continue
        checked += 1
        archs = subprocess.check_output(
            ["/usr/bin/lipo", "-archs", str(item)], text=True
        ).strip().split()
        if "arm64" not in archs or "x86_64" not in archs:
            raise RuntimeError(f"Mach-O not universal ({archs}): {item}")
        for arch in ("arm64", "x86_64"):
            otool_l = subprocess.check_output(
                ["/usr/bin/otool", "-arch", arch, "-L", str(item)], text=True
            )
            for line in otool_l.splitlines()[1:]:
                dep = line.strip().split()[0]
                if not dep.startswith(("/usr/lib/", "/System/Library/", "@rpath/", "@executable_path/")):
                    raise RuntimeError(f"Disallowed dylib '{dep}' in {item} ({arch})")
                if "/opt/homebrew" in dep:
                    raise RuntimeError(f"Homebrew dylib '{dep}' in {item} ({arch})")
            otool_load = subprocess.check_output(
                ["/usr/bin/otool", "-arch", arch, "-l", str(item)], text=True
            )
            in_build = False
            minos = ""
            for line in otool_load.splitlines():
                if "LC_BUILD_VERSION" in line:
                    in_build = True
                elif in_build and line.strip().startswith("minos "):
                    minos = line.strip().split()[1]
                    break
            if minos != "13.0":
                raise RuntimeError(f"minos={minos} (expected 13.0) in {item} ({arch})")
    if checked < 2:
        raise RuntimeError(f"Expected >= 2 Mach-O binaries in app, found {checked}")
    print(f"Mach-O audit PASS: {checked} binaries universal, minos=13.0, clean dylibs.")


def run_checksum_negative_test() -> None:
    """Prove build-tesseract.sh rejects a tampered cached download."""
    with tempfile.TemporaryDirectory(prefix="pandashot_t03a_sha_") as tmp_name:
        dl = Path(tmp_name) / "downloads"
        dl.mkdir(parents=True)
        for name in (
            "zlib-1.3.1.tar.gz",
            "libpng-1.6.44.tar.gz",
            "leptonica-1.85.0.tar.gz",
            "tesseract-5.5.0.tar.gz",
            "eng.traineddata",
            "tur.traineddata",
            "fra.traineddata",
        ):
            (dl / name).write_bytes(b"tampered")
        proc = subprocess.run(
            [
                str(REPO_ROOT / "scripts" / "build-tesseract.sh"),
                "--work-dir",
                tmp_name,
                "--verify-only",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            raise RuntimeError("build-tesseract.sh accepted tampered download!")
    print("Checksum negative self-test PASS: tampered download rejected.")


def run_forced_hang_test(app_path: Path, sample_png: Path) -> None:
    """Replace tesseract in a temp app copy with a sleeper and verify 20 s kill."""
    with tempfile.TemporaryDirectory(prefix="pandashot_t03a_hang_") as tmp_name:
        tmp_app = Path(tmp_name) / app_path.name
        shutil.copytree(app_path, tmp_app, symlinks=True)
        tess_path = tmp_app / "Contents" / "MacOS" / "tesseract"
        pid_file = Path(tmp_name) / "hang.pid"
        tess_path.write_text(
            f"#!/bin/sh\necho $$ > '{pid_file}'\nexec /bin/sleep 120\n",
            encoding="utf-8",
        )
        tess_path.chmod(0o755)
        bin_copy = get_app_binary(tmp_app)
        t0 = time.monotonic()
        proc = subprocess.run(
            [str(bin_copy), "--ocr-only", "--image", str(sample_png), "--scale", "2"],
            check=False,
            capture_output=True,
            text=True,
            timeout=35,
        )
        elapsed = time.monotonic() - t0
        if proc.returncode == 0:
            raise RuntimeError("Forced hang unexpectedly succeeded!")
        if not (19.0 <= elapsed <= 26.0):
            raise RuntimeError(f"Forced hang stopped at {elapsed:.2f}s (expected ~20s)")
        hung_pid = int(pid_file.read_text(encoding="utf-8").strip())
        time.sleep(0.2)
        try:
            os.kill(hung_pid, 0)
            raise RuntimeError(f"Hung process PID {hung_pid} left behind!")
        except ProcessLookupError:
            pass
    print(f"Forced-hang test PASS: stopped at {elapsed:.2f}s, PID {hung_pid} gone.")


def run_evaluator_negative_tests() -> None:
    """Prove evaluate_ocr catches wrong words and shifted boxes."""
    expected = [("hello", 100.0, 100.0, 24.0, 36.0)]
    acc_bad, _, _ = evaluate_ocr(expected, [{"text": "wrong", "left_px": 80, "top_px": 88, "width_px": 40, "height_px": 24}])
    acc_ok, box_bad, _ = evaluate_ocr(expected, [{"text": "hello", "left_px": 200, "top_px": 88, "width_px": 40, "height_px": 24}])
    if acc_bad >= 0.95 or acc_ok != 1.0 or box_bad >= 0.95:
        raise RuntimeError("Evaluator negative self-test failed.")
    print("Evaluator negative self-tests PASS: rejected wrong word and shifted box.")


def main() -> int:
    """Run all T03a checks."""
    print("=== T03a: Bundled Tesseract OCR verification ===")
    app_path = get_app_path()
    bin_path = get_app_binary(app_path)
    run_checksum_negative_test()
    run_evaluator_negative_tests()
    check_macho_bundle(app_path)
    for lang_file in ("eng.traineddata", "tur.traineddata", "fra.traineddata"):
        td = app_path / "Contents" / "Resources" / "tessdata" / lang_file
        if not td.is_file():
            raise RuntimeError(f"Missing bundled tessdata file in macOS app: {td}")

    rng = random.Random(int(time.time() * 1000))
    with tempfile.TemporaryDirectory(prefix="pandashot_t03a_") as tmp_name:
        tmp = Path(tmp_name)
        cases = [
            ("en_dark", EN_BANK, ["accurate", "document"], True, None),
            ("en_light", EN_BANK, ["accurate", "document"], False, None),
            ("tr_dark", TR_BANK, ["çalışma", "dağıtım", "ışık", "İstanbul", "örnek", "şeffaf", "üretim"], True, None),
            ("tr_light", TR_BANK, ["çalışma", "dağıtım", "ışık", "İstanbul", "örnek", "şeffaf", "üretim"], False, None),
            ("fr_dark", FR_BANK, ["café", "résumé", "élève", "château", "français", "cœur", "où", "hôte", "îlot", "maître", "déjà", "voilà"], True, "fr"),
            ("fr_light", FR_BANK, ["café", "résumé", "élève", "château", "français", "cœur", "où", "hôte", "îlot", "maître", "déjà", "voilà"], False, "fr"),
        ]
        sample_png: Path | None = None
        for name, bank, req, dark_on_light, ocr_lang in cases:
            png_path = tmp / f"{name}.png"
            sample_png = png_path
            expected, _ = render_asymmetric_fixture(
                png_path, bank, req, dark_on_light, 1600, 900, 8, 7, rng
            )
            for via_rosetta in (False, True):
                arch_label = "Rosetta x86_64" if via_rosetta else "arm64"
                res = run_ocr_cli(bin_path, png_path, 2.0, via_rosetta, lang=ocr_lang)
                w_acc, b_acc, combined = evaluate_ocr(expected, res["words"])
                print(
                    f"  {name} ({arch_label}): word={w_acc*100:.2f}%, "
                    f"box={b_acc*100:.2f}%, inverted={res['inverted']}, "
                    f"time={res['elapsed_ms']}ms"
                )
                if w_acc < 0.95:
                    raise RuntimeError(f"{name} ({arch_label}) word acc {w_acc:.3f} < 0.95")
                if b_acc < 0.95:
                    raise RuntimeError(f"{name} ({arch_label}) box acc {b_acc:.3f} < 0.95")
                if name.startswith("tr_"):
                    missing = [ch for ch in TURKISH_REQUIRED if ch not in combined]
                    if missing:
                        raise RuntimeError(
                            f"{name} ({arch_label}) missing Turkish chars: {missing}"
                        )
                if name.startswith("fr_"):
                    missing = [ch for ch in FRENCH_REQUIRED if ch not in combined]
                    if missing:
                        raise RuntimeError(
                            f"{name} ({arch_label}) missing French chars: {missing}"
                        )

        # Full 3024x1964 (>= 200 words) timing natively and through Rosetta.
        bench_png = tmp / "full_3024x1964_bench.png"
        mixed_bank = EN_BANK + TR_BANK
        bench_exp, _ = render_asymmetric_fixture(
            bench_png, mixed_bank, [], True, 3024, 1964, 24, 12, rng
        )
        for via_rosetta in (False, True):
            arch_label = "Rosetta x86_64" if via_rosetta else "arm64"
            res = run_ocr_cli(bin_path, bench_png, 2.0, via_rosetta)
            elapsed_s = float(res["elapsed_ms"]) / 1000.0
            flag = " [>5s: REPORT TO OWNER]" if elapsed_s > 5.0 else ""
            print(
                f"  3024x1964 bench ({len(bench_exp)} words, {arch_label}): "
                f"{elapsed_s:.3f}s{flag}"
            )

        assert sample_png is not None
        run_forced_hang_test(app_path, sample_png)

    print("PASS: T03a bundled OCR verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
