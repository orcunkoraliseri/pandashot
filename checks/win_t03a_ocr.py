"""WT03a: Bundled static Windows Tesseract OCR accuracy, boxes, DLL audit, and 20s timeout."""

from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402

FONT_PATH = r"C:\Windows\Fonts\arial.ttf"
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
    "planet", "silver", "copper", "harbor", "forest",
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

ALLOWED_DLL_RE = re.compile(
    r"^(KERNEL32|USER32|ADVAPI32|WS2_32|GDI32|SHELL32|OLE32|RPCRT4|BCRYPT|CRYPT32|NTDLL|MSVCRT|UCRTBASE|api-ms-win-crt-.*)\.dll$",
    re.IGNORECASE,
)


def normalize_word(text: str) -> str:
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
        font_px = rng.choice([24, 26, 28, 30, 32])
        font = ImageFont.truetype(FONT_PATH, font_px)
        line_h = float(font_px) * 1.4
        line_heights.append(line_h)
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

    candidates: list[tuple[float, int, int]] = []
    for e_idx, (exp_word, exp_cx, exp_cy, _exp_h, _line_h) in enumerate(expected):
        for a_idx, (a_word, a_cx, a_cy) in enumerate(actual_norm):
            if a_word == exp_word:
                dist = ((a_cx - exp_cx) ** 2 + (a_cy - exp_cy) ** 2) ** 0.5
                candidates.append((dist, e_idx, a_idx))
    candidates.sort(key=lambda x: x[0])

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


def check_tesseract_dlls(exe_path: Path) -> None:
    tess = exe_path.parent / "tesseract.exe"
    if not tess.is_file():
        tess = wc.REPO_ROOT / "src-tauri" / "binaries" / "tesseract-x86_64-pc-windows-gnu.exe"
    if not tess.is_file():
        raise RuntimeError(f"Bundled tesseract.exe missing: {tess}")
    objdump = wc.LOCAL_APPDATA / "pandashot-tools" / "mingw64" / "bin" / "objdump.exe"
    out = subprocess.check_output([str(objdump), "-p", str(tess)], text=True)
    dlls = [
        line.split("DLL Name:", 1)[1].strip()
        for line in out.splitlines()
        if "DLL Name:" in line
    ]
    bad = [d for d in dlls if not ALLOWED_DLL_RE.match(d)]
    if bad:
        raise RuntimeError(f"Disallowed DLLs in {tess}: {bad}")
    print(f"Static tesseract.exe DLL audit PASS ({len(dlls)} OS DLLs only).")


def run_checksum_negative_test() -> None:
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03a_sha_") as tmp_name:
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
                "powershell",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(wc.REPO_ROOT / "scripts" / "build-tesseract-windows.ps1"),
                "-WorkDir",
                tmp_name,
                "-VerifyOnly",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            raise RuntimeError("build-tesseract-windows.ps1 accepted tampered download!")
    print("Checksum negative self-test PASS: tampered download rejected.")


def build_sleeper_exe(dest: Path, pid_file: Path) -> None:
    gcc = wc.LOCAL_APPDATA / "pandashot-tools" / "mingw64" / "bin" / "gcc.exe"
    c_src = dest.with_suffix(".c")
    escaped_pid = str(pid_file).replace("\\", "\\\\")
    c_src.write_text(
        "#include <windows.h>\n"
        "#include <stdio.h>\n"
        "int main(void) {\n"
        f'  FILE *f = fopen("{escaped_pid}", "w");\n'
        '  if (f) { fprintf(f, "%lu\\n", (unsigned long)GetCurrentProcessId()); fclose(f); }\n'
        "  Sleep(120000);\n"
        "  return 0;\n"
        "}\n",
        encoding="utf-8",
    )
    subprocess.run([str(gcc), "-O2", "-static", str(c_src), "-o", str(dest)], check=True)
    c_src.unlink(missing_ok=True)


def is_pid_alive(pid: int) -> bool:
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return False
    try:
        code = ctypes.c_ulong(0)
        if ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
            return int(code.value) == STILL_ACTIVE
        return False
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def run_forced_hang_test(exe: Path, sample_png: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03a_hang_") as tmp_name:
        tmp = Path(tmp_name)
        app_dir = tmp / "app"
        app_dir.mkdir()
        exe_copy = app_dir / "pandashot.exe"
        shutil.copy2(exe, exe_copy)
        wv_dll = exe.parent / "WebView2Loader.dll"
        if wv_dll.is_file():
            shutil.copy2(wv_dll, app_dir / "WebView2Loader.dll")
        tessdata_src = exe.parent / "tessdata"
        if not tessdata_src.is_dir():
            tessdata_src = wc.REPO_ROOT / "src-tauri" / "resources" / "tesseract" / "tessdata"
        shutil.copytree(tessdata_src, app_dir / "tessdata")
        pid_file = tmp / "hang.pid"
        build_sleeper_exe(app_dir / "tesseract.exe", pid_file)

        st_file = tmp / "status.json"
        t0 = time.monotonic()
        proc = subprocess.run(
            [
                str(exe_copy),
                "--ocr-only",
                "--image",
                str(sample_png),
                "--scale",
                "2",
                "--status-file",
                str(st_file),
            ],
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
        time.sleep(0.3)
        if is_pid_alive(hung_pid):
            raise RuntimeError(f"Hung PID {hung_pid} left behind!")
    print(f"Forced-hang 20s kill test PASS: stopped at {elapsed:.2f}s, PID {hung_pid} gone.")


def run_ocr_cli(exe: Path, png_path: Path, scale: float, tmp: Path, lang: str | None = None) -> dict[str, object]:
    st_file = tmp / f"ocr_{png_path.stem}.json"
    cmd = [
        str(exe),
        "--ocr-only",
        "--image",
        str(png_path),
        "--scale",
        str(scale),
        "--status-file",
        str(st_file),
    ]
    if lang:
        cmd.extend(["--lang", lang])
    subprocess.run(
        cmd,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return json.loads(st_file.read_text(encoding="utf-8"))


def main() -> int:
    print("=== WT03a: Bundled static Windows Tesseract OCR verification ===")
    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Executable not found: {exe}")

    run_checksum_negative_test()
    check_tesseract_dlls(exe)

    # Evaluator negative self-test
    expected_neg = [("hello", 100.0, 100.0, 24.0, 36.0)]
    acc_bad, _, _ = evaluate_ocr(
        expected_neg, [{"text": "wrong", "left_px": 80, "top_px": 88, "width_px": 40, "height_px": 24}]
    )
    acc_ok, box_bad, _ = evaluate_ocr(
        expected_neg, [{"text": "hello", "left_px": 200, "top_px": 88, "width_px": 40, "height_px": 24}]
    )
    if acc_bad >= 0.95 or acc_ok != 1.0 or box_bad >= 0.95:
        raise RuntimeError("Evaluator negative self-test failed.")
    print("Evaluator negative self-tests PASS.")

    rng = random.Random(int(time.time() * 1000))
    with tempfile.TemporaryDirectory(prefix="pandashot_wt03a_") as tmp_name:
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
            res = run_ocr_cli(exe, png_path, 2.0, tmp, lang=ocr_lang)
            w_acc, b_acc, combined = evaluate_ocr(expected, res["words"])
            print(
                f"  {name}: word={w_acc*100:.2f}%, box={b_acc*100:.2f}%, "
                f"inverted={res['inverted']}, time={res['elapsed_ms']}ms"
            )
            if w_acc < 0.95:
                raise RuntimeError(f"{name} word accuracy {w_acc:.3f} < 0.95")
            if b_acc < 0.95:
                raise RuntimeError(f"{name} box accuracy {b_acc:.3f} < 0.95")
            if name.startswith("tr_"):
                missing = [ch for ch in TURKISH_REQUIRED if ch not in combined]
                if missing:
                    raise RuntimeError(f"{name} missing Turkish chars: {missing}")
            if name.startswith("fr_"):
                missing = [ch for ch in FRENCH_REQUIRED if ch not in combined]
                if missing:
                    raise RuntimeError(f"{name} missing French chars: {missing}")

        bench_png = tmp / "full_3024x1964_bench.png"
        bench_exp, _ = render_asymmetric_fixture(
            bench_png, EN_BANK + TR_BANK, [], True, 3024, 1964, 24, 12, rng
        )
        res_b = run_ocr_cli(exe, bench_png, 2.0, tmp)
        elapsed_s = float(res_b["elapsed_ms"]) / 1000.0
        flag = " [>5s: REPORT TO OWNER]" if elapsed_s > 5.0 else ""
        print(f"  3024x1964 bench ({len(bench_exp)} words): {elapsed_s:.3f}s{flag}")

        assert sample_png is not None
        run_forced_hang_test(exe, sample_png)

    print("PASS: WT03a bundled static Tesseract OCR checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
