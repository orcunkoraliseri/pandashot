"""AT00: Independent verification of the risky Android parts on an arm64-v8a Android 15 emulator."""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
import unicodedata

import pikepdf
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium

REPO_ROOT = Path(__file__).resolve().parent.parent
TRIAL_ROOT = REPO_ROOT / "spike" / "android-trial"
APK_PATH = TRIAL_ROOT / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
JNILIBS_ROOT = TRIAL_ROOT / "app" / "src" / "main" / "jniLibs"
METRICS_OUT = TRIAL_ROOT / "t00_metrics.json"
PACKAGE_NAME = "org.pandashot.trial"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")

TURKISH_REQUIRED = "çğıİöşü"
FRENCH_REQUIRED = "éèêàçùôîœ"

ALLOWED_ANDROID_LIBS = {
    "libc.so",
    "libm.so",
    "libdl.so",
    "liblog.so",
    "libandroid.so",
    "libz.so",
}

FORBIDDEN_PERMISSIONS = {
    "android.permission.INTERNET",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION",
    "android.permission.BIND_ACCESSIBILITY_SERVICE",
    "android.permission.READ_MEDIA_IMAGES",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.READ_EXTERNAL_STORAGE",
}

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


def run_cmd(cmd: list[str], *, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=check, timeout=timeout)


def find_sdk_tools() -> tuple[Path, Path, Path, Path]:
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or (Path.home() / "Library/Android/sdk"))
    adb = sdk / "platform-tools" / "adb"
    bt_dirs = sorted((sdk / "build-tools").glob("*")) if (sdk / "build-tools").is_dir() else []
    if not bt_dirs:
        raise RuntimeError(f"No Android build-tools found under {sdk}/build-tools")
    aapt2 = bt_dirs[-1] / "aapt2"
    ndk_dirs = sorted((sdk / "ndk").glob("*")) if (sdk / "ndk").is_dir() else []
    if not ndk_dirs:
        raise RuntimeError(f"No Android NDK found under {sdk}/ndk")
    readelf = ndk_dirs[-1] / "toolchains" / "llvm" / "prebuilt" / "darwin-x86_64" / "bin" / "llvm-readelf"
    for tool in (adb, aapt2, readelf):
        if not tool.is_file():
            raise RuntimeError(f"Required Android tool missing: {tool}")
    return sdk, adb, aapt2, readelf


def check_manifest_and_elf(aapt2: Path, readelf: Path) -> dict[str, object]:
    if not APK_PATH.is_file():
        raise RuntimeError(f"Trial APK not found: {APK_PATH}")

    perms_out = run_cmd([str(aapt2), "dump", "permissions", str(APK_PATH)]).stdout
    found_perms = re.findall(r"name='([^']+)'", perms_out)
    bad_perms = [p for p in found_perms if p in FORBIDDEN_PERMISSIONS]
    if bad_perms:
        raise RuntimeError(f"Forbidden permissions declared in APK manifest: {bad_perms}")
    print(f"Manifest permissions PASS: declared={found_perms} (0 forbidden)")

    elf_summary: dict[str, dict[str, object]] = {}
    for abi in ("arm64-v8a", "armeabi-v7a"):
        for lib_name in ("libpandashot_core.so", "libpandashot_ocr.so"):
            so_path = JNILIBS_ROOT / abi / lib_name
            if not so_path.is_file():
                raise RuntimeError(f"Missing native library: {so_path}")
            ph = run_cmd([str(readelf), "-l", str(so_path)]).stdout
            aligns = []
            for line in ph.splitlines():
                if line.strip().startswith("LOAD"):
                    m = re.search(r"0x([0-9a-fA-F]+)\s*$", line.strip())
                    if not m:
                        raise RuntimeError(f"Could not parse LOAD alignment in {so_path}: {line}")
                    val = int(m.group(1), 16)
                    aligns.append(val)
                    if val < 16384:
                        raise RuntimeError(f"ELF LOAD alignment < 16KB in {so_path}: 0x{val:x}")
            if not aligns:
                raise RuntimeError(f"No LOAD segments found in {so_path}")

            dyn = run_cmd([str(readelf), "-d", str(so_path)]).stdout
            needed = re.findall(r"Shared library:\s+\[([^\]]+)\]", dyn)
            bad_libs = [n for n in needed if n not in ALLOWED_ANDROID_LIBS]
            if bad_libs:
                raise RuntimeError(f"Unexpected NEEDED libraries in {so_path}: {bad_libs}")
            key = f"{abi}/{lib_name}"
            elf_summary[key] = {
                "size_bytes": so_path.stat().st_size,
                "min_align": min(aligns),
                "needed": needed,
            }
            print(f"ELF PASS [{key}]: size={so_path.stat().st_size:,}B, align>=0x{min(aligns):x}, needed={needed}")
    return {"declared_permissions": found_perms, "elf": elf_summary}


def get_emulator_serial(adb: Path) -> str:
    out = run_cmd([str(adb), "devices"]).stdout
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            return parts[0]
    raise RuntimeError(f"No online Android emulator/device found in `adb devices`:\n{out}")


def adb_cmd(adb: Path, serial: str, *args: str, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return run_cmd([str(adb), "-s", serial, *args], check=check, timeout=timeout)


def setup_emulator_app(adb: Path, serial: str) -> dict[str, object]:
    boot = adb_cmd(adb, serial, "shell", "getprop", "sys.boot_completed").stdout.strip()
    if boot != "1":
        raise RuntimeError(f"Emulator not booted (sys.boot_completed={boot!r})")
    abi = adb_cmd(adb, serial, "shell", "getprop", "ro.product.cpu.abi").stdout.strip()
    api = adb_cmd(adb, serial, "shell", "getprop", "ro.build.version.sdk").stdout.strip()
    model = adb_cmd(adb, serial, "shell", "getprop", "ro.product.model").stdout.strip()
    if abi != "arm64-v8a":
        raise RuntimeError(f"Expected arm64-v8a emulator, got {abi}")

    adb_cmd(adb, serial, "uninstall", PACKAGE_NAME, check=False)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    adb_cmd(adb, serial, "shell", "rm", "-rf", "/sdcard/Documents/PandaShot/*", "/sdcard/Pictures/pandashot_t00_*", check=False)
    adb_cmd(adb, serial, "shell", "am", "start", "-n", f"{PACKAGE_NAME}/.MainActivity")
    time.sleep(2.5)
    pid = adb_cmd(adb, serial, "shell", "pidof", PACKAGE_NAME, check=False).stdout.strip()
    if not pid:
        raise RuntimeError("Trial app did not stay alive after launch")

    pkg_dump = adb_cmd(adb, serial, "shell", "dumpsys", "package", PACKAGE_NAME).stdout
    granted_dangerous = []
    in_runtime = False
    for line in pkg_dump.splitlines():
        if "runtime permissions:" in line:
            in_runtime = True
            continue
        if in_runtime:
            if line and not line.startswith("      ") and not line.startswith("        "):
                in_runtime = False
                continue
            if "granted=true" in line:
                granted_dangerous.append(line.strip())
    if granted_dangerous:
        raise RuntimeError(f"Unexpected granted runtime permissions: {granted_dangerous}")

    print(f"Emulator & install PASS: serial={serial}, model={model}, api={api}, abi={abi}, pid={pid}, runtime_perms=0")
    return {"serial": serial, "model": model, "api": api, "abi": abi, "initial_pid": pid}


def push_and_get_content_uri(adb: Path, serial: str, local_png: Path, remote_name: str) -> str:
    remote_path = f"/storage/emulated/0/Pictures/{remote_name}"
    adb_cmd(adb, serial, "push", str(local_png), remote_path)
    adb_cmd(
        adb,
        serial,
        "shell",
        "content",
        "call",
        "--uri",
        "content://media",
        "--method",
        "scan_file",
        "--arg",
        remote_path,
        check=False,
    )
    deadline = time.time() + 15.0
    pat = re.compile(rf"_id=(\d+),\s*_display_name={re.escape(remote_name)}(?:,|$)")
    while time.time() < deadline:
        q = adb_cmd(
            adb,
            serial,
            "shell",
            "content",
            "query",
            "--uri",
            "content://media/external/images/media",
            "--projection",
            "_id:_display_name",
            check=False,
        ).stdout
        for line in q.splitlines():
            m = pat.search(line)
            if m:
                return f"content://media/external/images/media/{m.group(1)}"
        time.sleep(0.5)
    raise RuntimeError(f"MediaStore did not index pushed screenshot: {remote_path}")


def dispatch_share_and_wait(
    adb: Path,
    serial: str,
    local_png: Path,
    run_id: str,
    *,
    lang_spec: str = "eng+tur+fra",
    scale: float = 3.0,
    force_hang_ms: int = 0,
    skip_ocr: bool = False,
    timeout_s: float = 90.0,
    out_dir: Path,
) -> tuple[dict[str, object], Path, float]:
    remote_name = f"pandashot_t00_{run_id}.png"
    content_uri = push_and_get_content_uri(adb, serial, local_png, remote_name)
    result_remote = f"/sdcard/Android/data/{PACKAGE_NAME}/files/result_{run_id}.json"
    adb_cmd(adb, serial, "shell", "rm", "-f", result_remote, check=False)

    t0 = time.monotonic()
    adb_cmd(
        adb,
        serial,
        "shell",
        "am",
        "start",
        "-n",
        f"{PACKAGE_NAME}/.MainActivity",
        "-a",
        "android.intent.action.SEND",
        "-d",
        content_uri,
        "-t",
        "image/png",
        "--eu",
        "android.intent.extra.STREAM",
        content_uri,
        "--grant-read-uri-permission",
        "--es",
        "extra_run_id",
        run_id,
        "--es",
        "extra_lang",
        lang_spec,
        "--es",
        "extra_scale",
        str(scale),
        "--el",
        "extra_force_hang_ms",
        str(force_hang_ms),
        "--ez",
        "extra_skip_ocr",
        "true" if skip_ocr else "false",
    )

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        chk = adb_cmd(adb, serial, "shell", "test", "-f", result_remote, check=False)
        if chk.returncode == 0:
            break
        time.sleep(0.3)
    else:
        logcat = adb_cmd(adb, serial, "logcat", "-d", "-t", "80", check=False).stdout
        raise RuntimeError(f"Timed out waiting for {result_remote}.\nRecent logcat:\n{logcat[-2000:]}")

    wall_s = time.monotonic() - t0
    local_json = out_dir / f"result_{run_id}.json"
    adb_cmd(adb, serial, "pull", result_remote, str(local_json))
    data = json.loads(local_json.read_text(encoding="utf-8"))
    if not data.get("ok"):
        raise RuntimeError(f"Trial run {run_id} returned error: {data}")

    display_name = data["display_name"]
    pdf_remote = f"/sdcard/Documents/PandaShot/{display_name}"
    local_pdf = out_dir / display_name
    adb_cmd(adb, serial, "pull", pdf_remote, str(local_pdf))
    return data, local_pdf, wall_s


def compare_exact_pdf(
    pdf_path: Path,
    ref_img: Image.Image,
    ref_icc: bytes | None,
    scale: float,
) -> None:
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
            raise RuntimeError(f"MediaBox mismatch: got={mb}, exp=[0, 0, {exp_w}, {exp_h}]")
        im = page.Resources.XObject["/Im0"]
        if im.get("/Filter") != pikepdf.Name("/FlateDecode"):
            raise RuntimeError(f"Unexpected filter: {im.get('/Filter')}")
        if "/Decode" in im:
            raise RuntimeError(f"Unexpected /Decode entry: {im.get('/Decode')}")
        cs = im.get("/ColorSpace")
        if ref_icc:
            if not (isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased")):
                raise RuntimeError(f"Expected /ICCBased ColorSpace, got {cs}")
            pdf_icc = bytes(cs[1].read_bytes())
            if pdf_icc != ref_icc:
                raise RuntimeError(f"ICC mismatch: pdf={len(pdf_icc)}B vs ref={len(ref_icc)}B")
        raw_px = bytes(im.read_bytes())
        ref_px = ref_img.convert("RGB").tobytes()
        if raw_px != ref_px:
            diffs = 0
            for i in range(0, min(len(raw_px), len(ref_px)), 3):
                if raw_px[i : i + 3] != ref_px[i : i + 3]:
                    diffs += 1
            raise RuntimeError(f"Pixel mismatch: diffs={diffs} (len pdf={len(raw_px)}, ref={len(ref_px)})")


def make_pattern_png(path: Path, icc_bytes: bytes) -> Image.Image:
    w, h = 1080, 2400
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        g = (y * 255) // (h - 1)
        for x in range(w):
            r = (x * 255) // (w - 1)
            b = ((x ^ y) & 0xFF)
            px[x, y] = (r, g, b)
    draw = ImageDraw.Draw(img)
    # 1-pixel crisp border and markers
    draw.rectangle([0, 0, w - 1, h - 1], outline=(255, 0, 128), width=1)
    draw.line([(10, 10), (w - 11, 10)], fill=(0, 255, 255), width=1)
    draw.line([(10, 12), (w - 11, 12)], fill=(255, 255, 0), width=1)
    draw.rectangle([100, 200, 300, 400], fill=(12, 34, 56), outline=(250, 251, 252), width=1)
    img.save(path, format="PNG", icc_profile=icc_bytes)
    return img


def normalize_token(tok: str) -> str:
    nfc = unicodedata.normalize("NFC", tok)
    return "".join(ch for ch in nfc if ch.isalnum())


def make_text_screen(
    path: Path,
    words: list[str],
    *,
    width: int,
    height: int,
    dark: bool,
    font_size: int = 36,
) -> tuple[Image.Image, list[str]]:
    bg = (22, 24, 28) if dark else (248, 248, 246)
    fg = (242, 244, 246) if dark else (20, 22, 26)
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, font_size)

    margin_x = 56
    y = 72
    line_step = int(font_size * 1.65)
    placed_words: list[str] = []
    idx = 0
    while idx < len(words) and y + line_step < height - 60:
        line_words: list[str] = []
        while idx < len(words):
            cand = " ".join(line_words + [words[idx]])
            bbox = draw.textbbox((0, 0), cand, font=font)
            if bbox[2] - bbox[0] > width - 2 * margin_x and line_words:
                break
            line_words.append(words[idx])
            idx += 1
        draw.text((margin_x, y), " ".join(line_words), fill=fg, font=font)
        placed_words.extend(line_words)
        y += line_step

    img.save(path, format="PNG")
    return img, placed_words


def compute_word_accuracy(expected_words: list[str], extracted_text: str) -> tuple[float, int, int]:
    exp_tokens = [normalize_token(w) for w in expected_words]
    exp_tokens = [t for t in exp_tokens if t]
    got_tokens = [normalize_token(w) for w in extracted_text.split()]
    got_tokens = [t for t in got_tokens if t]

    # Multiset / ordered-greedy match so duplicates are counted accurately.
    got_counts: dict[str, int] = {}
    for t in got_tokens:
        got_counts[t] = got_counts.get(t, 0) + 1
    matched = 0
    for t in exp_tokens:
        if got_counts.get(t, 0) > 0:
            matched += 1
            got_counts[t] -= 1
    acc = (matched / len(exp_tokens)) * 100.0 if exp_tokens else 0.0
    return acc, matched, len(exp_tokens)


def check_searchable_pdf_rendering(pdf_path: Path, ref_img: Image.Image, scale: float) -> str:
    compare_exact_pdf(pdf_path, ref_img, None, scale)
    with pikepdf.open(pdf_path) as pdf:
        content = bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
        if "3 Tr" not in content:
            raise RuntimeError("Missing invisible text rendering mode '3 Tr' in PDF content stream")
        # Strip BT..ET text blocks into a temp copy and compare raster render.
        stripped = re.sub(r"BT\b.*?\bET\n?", "", content, flags=re.S)
        with tempfile.TemporaryDirectory(prefix="ps_render_") as td:
            stripped_path = Path(td) / "notext.pdf"
            pdf.pages[0].Contents = pdf.make_stream(stripped.encode("latin1"))
            pdf.save(stripped_path)
            doc_text = pdfium.PdfDocument(str(pdf_path))
            doc_plain = pdfium.PdfDocument(str(stripped_path))
            try:
                extracted = doc_text[0].get_textpage().get_text_range()
                bmp_text = doc_text[0].render(scale=1.0).to_pil().convert("RGB")
                bmp_plain = doc_plain[0].render(scale=1.0).to_pil().convert("RGB")
                if bmp_text.tobytes() != bmp_plain.tobytes():
                    raise RuntimeError("Searchable text layer changed rendered PDF pixels!")
            finally:
                doc_text.close()
                doc_plain.close()
    return extracted


def main() -> int:
    print("=== AT00: Android risky-parts trial ===")
    sdk, adb, aapt2, readelf = find_sdk_tools()
    serial = get_emulator_serial(adb)

    metrics: dict[str, object] = {
        "sdk": str(sdk),
        "manifest_and_elf": check_manifest_and_elf(aapt2, readelf),
        "emulator": setup_emulator_app(adb, serial),
        "ocr_cases": [],
    }

    with tempfile.TemporaryDirectory(prefix="pandashot_at00_") as tmp_str:
        tmp = Path(tmp_str)

        # Check 3: Exact lossless PDF + Display P3 ICC + negative self-test.
        icc_bytes = DISPLAY_P3_ICC.read_bytes()
        pat_png = tmp / "pattern_p3.png"
        pat_img = make_pattern_png(pat_png, icc_bytes)
        res_pat, pat_pdf, pat_wall = dispatch_share_and_wait(
            adb, serial, pat_png, "pattern_p3", scale=3.0, skip_ocr=True, out_dir=tmp
        )
        compare_exact_pdf(pat_pdf, pat_img, icc_bytes, 3.0)
        # Negative self-test: mutate 1 pixel and assert compare_exact_pdf fails.
        bad_img = pat_img.copy()
        r, g, b = bad_img.getpixel((50, 50))
        bad_img.putpixel((50, 50), ((r + 1) % 256, g, b))
        try:
            compare_exact_pdf(pat_pdf, bad_img, icc_bytes, 3.0)
            raise RuntimeError("Negative self-test failed: 1-pixel mutation was not caught!")
        except RuntimeError as exc:
            if "Pixel mismatch" not in str(exc):
                raise
        print(
            f"Exact PDF + Display P3 ICC PASS: 1080x2400 (360.0x800.0pt), 0 pixel diffs, "
            f"ICC={len(icc_bytes)}B, wall={pat_wall:.2f}s (negative 1-px test caught)"
        )
        metrics["pattern_p3"] = {
            "icc_bytes": len(icc_bytes),
            "wall_s": round(pat_wall, 3),
            "display_name": res_pat["display_name"],
        }

        # Check 4: EN / TR / FR dark & light 1080x2400 + 1080x5000 scrolling benchmark.
        rng = random.Random(20261231)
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
                # Ensure all required accented characters appear early, then shuffle rest.
                prefix = list(bank[:10])
                rest = list(bank[10:])
                rng.shuffle(rest)
                words = (prefix + rest) * 2
            png_path = tmp / f"{name}.png"
            ref_img, placed = make_text_screen(png_path, words, width=w, height=h, dark=dark)
            placed_nfc = unicodedata.normalize("NFC", " ".join(placed))
            missing_in_fixture = [ch for ch in req_chars if ch not in placed_nfc]
            if missing_in_fixture:
                raise RuntimeError(f"Fixture {name} does not contain required chars: {missing_in_fixture}")
            res, pdf_path, wall_s = dispatch_share_and_wait(
                adb, serial, png_path, name, lang_spec=lang_spec, scale=3.0, out_dir=tmp
            )
            extracted = check_searchable_pdf_rendering(pdf_path, ref_img, 3.0)
            acc, matched, total = compute_word_accuracy(placed, extracted)
            ext_nfc = unicodedata.normalize("NFC", extracted)
            missing_chars = [ch for ch in req_chars if ch not in ext_nfc]
            case_info = {
                "name": name,
                "size": f"{w}x{h}",
                "dark": dark,
                "lang_spec": lang_spec,
                "expected_words": total,
                "matched_words": matched,
                "accuracy_pct": round(acc, 2),
                "ocr_elapsed_ms": res.get("ocr_elapsed_ms"),
                "wall_s": round(wall_s, 2),
                "inverted": res.get("inverted"),
                "missing_chars": missing_chars,
            }
            metrics["ocr_cases"].append(case_info)
            print(
                f"OCR [{name}] {w}x{h} ({lang_spec}): {matched}/{total} ({acc:.2f}%), "
                f"ocr={res.get('ocr_elapsed_ms')}ms, wall={wall_s:.2f}s, inv={res.get('inverted')}"
            )
            if acc < min_acc:
                raise RuntimeError(f"OCR accuracy too low for {name}: {acc:.2f}% < {min_acc}%")
            if missing_chars:
                raise RuntimeError(f"Missing required chars in {name}: {missing_chars}")

        # Check 5: Forced 20-second timeout hard kill of :ocr process.
        main_pid_before = adb_cmd(adb, serial, "shell", "pidof", PACKAGE_NAME).stdout.strip()
        hang_png = tmp / "hang_test.png"
        hang_img, _ = make_text_screen(hang_png, EN_BANK[:20], width=600, height=800, dark=False)
        res_hang, hang_pdf, hang_wall = dispatch_share_and_wait(
            adb,
            serial,
            hang_png,
            "hang_20s",
            lang_spec="eng+tur+fra",
            scale=3.0,
            force_hang_ms=60000,
            timeout_s=45.0,
            out_dir=tmp,
        )
        time.sleep(1.0)
        main_pid_after = adb_cmd(adb, serial, "shell", "pidof", PACKAGE_NAME).stdout.strip()
        ocr_pids_after = adb_cmd(adb, serial, "shell", "pidof", f"{PACKAGE_NAME}:ocr", check=False).stdout.split()
        killed_pid = str(res_hang.get("ocr_pid"))
        if not res_hang.get("timed_out"):
            raise RuntimeError(f"Expected timed_out=true on forced hang, got {res_hang}")
        if not (18.0 <= hang_wall <= 32.0):
            raise RuntimeError(f"Timeout wall time out of expected 18-32s range: {hang_wall:.2f}s")
        if killed_pid in ocr_pids_after:
            raise RuntimeError(f"Hung :ocr PID {killed_pid} is still alive: {ocr_pids_after}")
        if main_pid_after != main_pid_before:
            raise RuntimeError(f"Main UI process restarted/crashed: before={main_pid_before}, after={main_pid_after}")
        compare_exact_pdf(hang_pdf, hang_img, None, 3.0)
        print(
            f"20s Timeout Kill PASS: timed_out=True, wall={hang_wall:.2f}s, "
            f"killed :ocr pid={killed_pid}, main pid={main_pid_after} stayed alive, image-only PDF exact"
        )
        metrics["timeout_kill"] = {
            "timed_out": True,
            "wall_s": round(hang_wall, 2),
            "killed_ocr_pid": killed_pid,
            "main_pid_unchanged": main_pid_after,
        }

    # Check 6: src-tauri/ untouched.
    tauri_diff = run_cmd(["git", "diff", "--name-only", "src-tauri/"]).stdout.strip()
    if tauri_diff:
        raise RuntimeError(f"src-tauri/ was modified during AT00: {tauri_diff}")
    print("Desktop safety PASS: src-tauri/ untouched.")

    METRICS_OUT.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"PASS: AT00 trial passed. Metrics written to {METRICS_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
