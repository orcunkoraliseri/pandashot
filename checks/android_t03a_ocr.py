"""AT03a: Verify bundled Android Tesseract OCR in isolated :ocr service (EN/TR/FR, boxes, scrolling, 20s kill, ELF 16KB)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile
import time
import unicodedata

from PIL import Image, ImageDraw, ImageFont

from android_test_helpers import (
    clear_debug_result,
    pull_debug_file,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
JNILIBS_ROOT = ANDROID_DIR / "app" / "src" / "main" / "jniLibs"
PACKAGE_NAME = "org.pandashot.android"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"

TURKISH_REQUIRED = "çğıİöşü"
FRENCH_REQUIRED = "éèêàçùôîœ"
ALLOWED_ANDROID_LIBS = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so", "libz.so"}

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
    "café", "résumé", "élève", "château", "déjà", "voilà", "français", "cœur",
    "où", "hôte", "île", "fenêtre", "forêt", "garçon", "leçon", "mémoire", "numéro",
    "opéra", "poème", "qualité", "réseau", "sécurité", "théâtre", "unité",
    "vérité", "œuvre", "année", "bibliothèque", "caméra", "départ", "école",
    "façade", "général", "héros", "idée", "journée", "kilomètre", "lumière",
    "matière", "naïve", "océan", "papier", "quartier", "rivière", "soleil",
    "tableau", "univers", "voyage", "modèle", "système", "fichier", "image",
    "capture", "écran", "dossier", "lecture", "recherche", "format", "texte",
    "page", "ligne", "lettre",
]


def run_cmd(cmd: list[str], *, cwd: Path | None = None, check: bool = True, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check, timeout=timeout)


def find_tools() -> tuple[Path, Path]:
    sdk = Path(os.environ.get("ANDROID_HOME") or (Path.home() / "Library/Android/sdk"))
    adb = sdk / "platform-tools" / "adb"
    ndk_dirs = sorted((sdk / "ndk").glob("*"))
    readelf = ndk_dirs[-1] / "toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf"
    return adb, readelf


def get_emulator_serial(adb: Path) -> str:
    out = run_cmd([str(adb), "devices"]).stdout
    online = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            online.append(parts[0])
    wanted = os.environ.get("ANDROID_SERIAL", "").strip()
    if wanted:
        if wanted in online:
            return wanted
        raise RuntimeError(f"ANDROID_SERIAL={wanted!r} not online: {online}")
    if online:
        return online[0]
    raise RuntimeError(f"No online Android emulator:\n{out}")


def adb_cmd(adb: Path, serial: str, *args: str, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return run_cmd([str(adb), "-s", serial, *args], check=check, timeout=timeout)


def push_and_get_uri(adb: Path, serial: str, local_file: Path, remote_name: str) -> str:
    remote_path = f"/storage/emulated/0/Pictures/{remote_name}"
    adb_cmd(adb, serial, "push", str(local_file), remote_path)
    adb_cmd(
        adb, serial, "shell", "content", "call",
        "--uri", "content://media", "--method", "scan_file", "--arg", remote_path,
        check=False,
    )
    adb_cmd(
        adb, serial, "shell", "am", "broadcast",
        "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
        "-d", f"file://{remote_path}",
        check=False,
    )
    pat = re.compile(rf"_id=(\d+),\s*_display_name={re.escape(remote_name)}(?:,|$)")
    deadline = time.time() + 15.0
    while time.time() < deadline:
        q = adb_cmd(
            adb, serial, "shell", "content", "query",
            "--uri", "content://media/external/images/media",
            "--projection", "_id:_display_name",
            check=False,
        ).stdout
        for line in q.splitlines():
            m = pat.search(line)
            if m:
                return f"content://media/external/images/media/{m.group(1)}"
        time.sleep(0.4)
    raise RuntimeError(f"MediaStore did not index {remote_path}")


def run_ocr_fixture(
    adb: Path,
    serial: str,
    local_png: Path,
    run_id: str,
    *,
    lang_spec: str,
    scale: float = 3.0,
    force_hang_ms: int = 0,
    out_dir: Path,
    timeout_s: float = 60.0,
) -> tuple[dict[str, object], str, float]:
    uri = push_and_get_uri(adb, serial, local_png, f"ps_at03a_{run_id}.png")
    clear_debug_result(adb, serial, run_id)
    t0 = time.monotonic()
    adb_cmd(
        adb, serial, "shell", "am", "start",
        "-n", f"{PACKAGE_NAME}/.DebugTestActivity",
        "-d", uri,
        "-t", "image/png",
        "--grant-read-uri-permission",
        "--es", "mode", "ocr",
        "--es", "run_id", run_id,
        "--es", "lang_spec", lang_spec,
        "--es", "scale", str(scale),
        "--el", "force_hang_ms", str(force_hang_ms),
    )
    data = wait_for_debug_result(adb, serial, run_id, out_dir, timeout_s=timeout_s)
    wall_s = time.monotonic() - t0
    tsv_text = ""
    if data.get("ok") and data.get("tsv_name"):
        local_tsv = out_dir / str(data["tsv_name"])
        pull_debug_file(adb, serial, str(data["tsv_name"]), local_tsv)
        tsv_text = local_tsv.read_text(encoding="utf-8")
    return data, tsv_text, wall_s


def parse_tsv(tsv: str) -> list[dict[str, object]]:
    words = []
    for idx, line in enumerate(tsv.splitlines()):
        if idx == 0:
            continue
        cols = line.split("\t")
        if len(cols) >= 12 and cols[0] == "5" and cols[11].strip():
            words.append({
                "text": cols[11].strip(),
                "left": int(cols[6]),
                "top": int(cols[7]),
                "width": int(cols[8]),
                "height": int(cols[9]),
            })
    return words


def norm(tok: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFC", tok) if ch.isalnum())


def make_text_screen(path: Path, words: list[str], *, width: int, height: int, dark: bool, font_size: int = 36) -> list[str]:
    bg = (22, 24, 28) if dark else (248, 248, 246)
    fg = (242, 244, 246) if dark else (20, 22, 26)
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, font_size)
    margin_x, y, step = 56, 72, int(font_size * 1.65)
    placed: list[str] = []
    i = 0
    while i < len(words) and y + step < height - 60:
        line: list[str] = []
        while i < len(words):
            cand = " ".join(line + [words[i]])
            bbox = draw.textbbox((0, 0), cand, font=font)
            if bbox[2] - bbox[0] > width - 2 * margin_x and line:
                break
            line.append(words[i])
            i += 1
        draw.text((margin_x, y), " ".join(line), fill=fg, font=font)
        placed.extend(line)
        y += step
    img.save(path, format="PNG")
    return placed


def make_asymmetric_box_fixture(path: Path) -> tuple[list[tuple[str, float, float]], int]:
    """Creates an asymmetric multi-line layout (varied indents & line lengths) and returns (word, true_cx, true_cy) + line_height."""
    font_size = 40
    img = Image.new("RGB", (1080, 1400), (250, 250, 248))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, font_size)
    lines = [
        (70, 100, ["İstanbul", "window", "capture", "accurate"]),
        (260, 230, ["çalışma", "document", "border", "pixels"]),
        (110, 380, ["dağıtım", "ışık", "örnek", "şeffaf", "üretim"]),
        (340, 540, ["güneş", "öğrenci", "ağaç", "screen"]),
        (80, 720, ["bilgisayar", "ekran", "görsel", "kalite"]),
        (220, 900, ["dosya", "klasör", "yazılım", "sistem"]),
        (140, 1080, ["güvenli", "başarılı", "hızlı", "ölçüm"]),
    ]
    truth: list[tuple[str, float, float]] = []
    space_w = draw.textbbox((0, 0), " ", font=font)[2]
    for x, y, words in lines:
        cur_x = x
        for word in words:
            bbox = draw.textbbox((cur_x, y), word, font=font)
            draw.text((cur_x, y), word, fill=(18, 20, 24), font=font)
            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0
            truth.append((word, cx, cy))
            cur_x = bbox[2] + space_w + 8
    img.save(path, format="PNG")
    return truth, font_size


def main() -> int:
    print("=== AT03a: Bundled Tesseract OCR in isolated :ocr service ===")
    adb, readelf = find_tools()

    # 1. SHA-256 verification + ELF 16 KB alignment & clean system libraries.
    run_cmd([str(REPO_ROOT / "scripts" / "build-tesseract-android.sh"), "--verify-only"], cwd=REPO_ROOT)
    for abi in ("arm64-v8a", "armeabi-v7a"):
        for lib in ("libpandashot_core.so", "libpandashot_ocr.so"):
            so = JNILIBS_ROOT / abi / lib
            if not so.is_file():
                raise RuntimeError(f"Missing {so}")
            ph = run_cmd([str(readelf), "-l", str(so)]).stdout
            for line in ph.splitlines():
                if line.strip().startswith("LOAD"):
                    m = re.search(r"0x([0-9a-fA-F]+)\s*$", line.strip())
                    if not m or int(m.group(1), 16) < 16384:
                        raise RuntimeError(f"16 KB alignment failed in {so}: {line}")
            dyn = run_cmd([str(readelf), "-d", str(so)]).stdout
            needed = re.findall(r"Shared library:\s+\[([^\]]+)\]", dyn)
            bad = [n for n in needed if n not in ALLOWED_ANDROID_LIBS]
            if bad:
                raise RuntimeError(f"Unexpected NEEDED libs in {so}: {bad}")
    print("SHA-256 & ELF 16KB / NEEDED audit PASS (arm64-v8a & armeabi-v7a)")

    # Confirm THIRD_PARTY.md documents Android components.
    tp_text = (REPO_ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")
    if "## Android components" not in tp_text or "cpu-features" not in tp_text:
        raise RuntimeError("THIRD_PARTY.md missing Android components section")
    print("THIRD_PARTY.md Android components check PASS")

    # Install latest debug APK.
    run_cmd(["./gradlew", "--no-daemon", "assembleDebug"], cwd=ANDROID_DIR)
    serial = get_emulator_serial(adb)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    adb_cmd(adb, serial, "shell", "rm", "-rf", "/sdcard/Pictures/ps_at03a_*", check=False)

    with tempfile.TemporaryDirectory(prefix="pandashot_at03a_") as td:
        tmp = Path(td)
        # Fresh random seed on each run per spec.
        rng = random.Random()
        cases = [
            ("en_light", EN_BANK, "eng+tur+fra", 1080, 2400, False, "", 95.0),
            ("en_dark", EN_BANK, "eng+tur+fra", 1080, 2400, True, "", 95.0),
            ("tr_light", TR_BANK, "eng+tur+fra", 1080, 2400, False, TURKISH_REQUIRED, 95.0),
            ("tr_dark", TR_BANK, "eng+tur+fra", 1080, 2400, True, TURKISH_REQUIRED, 95.0),
            ("fr_light", FR_BANK, "fra+eng+tur", 1080, 2400, False, FRENCH_REQUIRED, 95.0),
            ("fr_dark", FR_BANK, "fra+eng+tur", 1080, 2400, True, FRENCH_REQUIRED, 95.0),
            ("scroll_1080x5000", EN_BANK + TR_BANK + FR_BANK, "eng+tur+fra", 1080, 5000, False, "", 90.0),
        ]

        for name, bank, lang_spec, w, h, dark, req_chars, min_acc in cases:
            if name == "scroll_1080x5000":
                words = list(EN_BANK[:65]) + list(TR_BANK[:60]) + list(FR_BANK[:55])
            else:
                prefix = list(bank[:10])
                rest = list(bank[10:])
                rng.shuffle(rest)
                words = (prefix + rest) * 2
            png = tmp / f"{name}.png"
            placed = make_text_screen(png, words, width=w, height=h, dark=dark)
            res, tsv, wall = run_ocr_fixture(adb, serial, png, name, lang_spec=lang_spec, out_dir=tmp)
            if not res.get("ok"):
                raise RuntimeError(f"OCR failed for {name}: {res}")
            got_words = parse_tsv(tsv)
            got_counts: dict[str, int] = {}
            for gw in got_words:
                t = norm(str(gw["text"]))
                if t:
                    got_counts[t] = got_counts.get(t, 0) + 1
            exp_tokens = [norm(w) for w in placed if norm(w)]
            matched = 0
            for t in exp_tokens:
                if got_counts.get(t, 0) > 0:
                    matched += 1
                    got_counts[t] -= 1
            acc = (matched / len(exp_tokens)) * 100.0
            joined_nfc = unicodedata.normalize("NFC", " ".join(str(gw["text"]) for gw in got_words))
            missing = [ch for ch in req_chars if ch not in joined_nfc]
            print(f"OCR [{name}] {w}x{h} ({lang_spec}): {matched}/{len(exp_tokens)} ({acc:.2f}%), ocr={res['elapsed_ms']}ms, inv={res['inverted']}")
            if acc < min_acc:
                raise RuntimeError(f"OCR accuracy below {min_acc}% for {name}: {acc:.2f}%")
            if missing:
                raise RuntimeError(f"Missing required chars in {name}: {missing}")

        # Asymmetric box center accuracy check (>= 95% within half line height).
        box_png = tmp / "asym_boxes.png"
        truth, line_h = make_asymmetric_box_fixture(box_png)
        res_b, tsv_b, _ = run_ocr_fixture(adb, serial, box_png, "asym_boxes", lang_spec="eng+tur+fra", out_dir=tmp)
        assert res_b.get("ok")
        got_b = parse_tsv(tsv_b)
        tol = line_h / 2.0
        good_boxes = 0
        for word, tcx, tcy in truth:
            nt = norm(word)
            hit = False
            for gw in got_b:
                if norm(str(gw["text"])) == nt:
                    gcx = gw["left"] + gw["width"] / 2.0
                    gcy = gw["top"] + gw["height"] / 2.0
                    if abs(gcx - tcx) <= tol and abs(gcy - tcy) <= tol:
                        hit = True
                        break
            if hit:
                good_boxes += 1
        box_pct = (good_boxes / len(truth)) * 100.0
        print(f"Asymmetric box center accuracy PASS: {good_boxes}/{len(truth)} ({box_pct:.2f}% within {tol:.1f}px)")
        if box_pct < 95.0:
            raise RuntimeError(f"Box accuracy < 95%: {box_pct:.2f}%")

        # Forced 20-second timeout kill check.
        main_pid_before = adb_cmd(adb, serial, "shell", "pidof", PACKAGE_NAME).stdout.strip()
        res_h, _, wall_h = run_ocr_fixture(
            adb, serial, box_png, "hang20", lang_spec="eng+tur+fra", force_hang_ms=60000, out_dir=tmp
        )
        time.sleep(1.0)
        main_pid_after = adb_cmd(adb, serial, "shell", "pidof", PACKAGE_NAME).stdout.strip()
        ocr_pids = adb_cmd(adb, serial, "shell", "pidof", f"{PACKAGE_NAME}:ocr", check=False).stdout.split()
        killed_pid = str(res_h.get("ocr_pid"))
        if not res_h.get("timed_out") or not (18.0 <= wall_h <= 32.0):
            raise RuntimeError(f"Expected ~20s timeout, got wall={wall_h:.2f}s, res={res_h}")
        if killed_pid in ocr_pids:
            raise RuntimeError(f":ocr PID {killed_pid} survived timeout kill: {ocr_pids}")
        if main_pid_after != main_pid_before:
            raise RuntimeError(f"Main PID changed: before={main_pid_before}, after={main_pid_after}")
        print(f"20s timeout kill PASS: wall={wall_h:.2f}s, killed :ocr pid={killed_pid}, main pid={main_pid_after} alive")

    print("PASS: AT03a passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
