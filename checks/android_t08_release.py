"""AT08: Build signed release APK & Play-ready AAB, run full manifest/DEX/ELF/legal/cleanliness/Airplane-Mode/1-PDF-per-share/real-Delete release audit."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil
import tempfile
import time
import unicodedata
import zipfile

import pikepdf
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    clean_pandashot_dir,
    find_node_center,
    find_sdk_tools,
    get_layout_windows,
    get_pandashot_dir,
    get_sdk_int,
    get_serial,
    list_pandashot_pdfs,
    list_trashed_pdfs,
    push_and_get_uri,
    run_cmd,
    set_airplane_mode,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
RELEASE_APK = REPO_ROOT / "dist-release" / "PandaShot-Android.apk"
RELEASE_AAB = REPO_ROOT / "dist-release" / "PandaShot-Android.aab"
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")

FORBIDDEN_PERMISSIONS = {
    "android.permission.INTERNET",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION",
    "android.permission.BIND_ACCESSIBILITY_SERVICE",
    "android.permission.READ_MEDIA_IMAGES",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.READ_EXTERNAL_STORAGE",
}

FORBIDDEN_DEX_NEEDLES = [
    b"Lcom/google/android/gms/",
    b"Lcom/google/firebase/",
    b"Lokhttp3/",
    b"Lretrofit2/",
    b"Lio/ktor/",
    b"Lcom/android/volley/",
]

ALLOWED_ANDROID_LIBS = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so", "libz.so"}


def audit_apk_cleanliness(apk_path: Path) -> None:
    """Confirm no PDFs or private sample artifacts exist inside the APK."""
    with zipfile.ZipFile(apk_path, "r") as zf:
        names = zf.namelist()
    bad_pdfs = [n for n in names if n.lower().endswith(".pdf")]
    if bad_pdfs:
        raise RuntimeError(f"Unexpected PDF(s) bundled in APK {apk_path}: {bad_pdfs}")
    bad_priv = [n for n in names if "private_sample" in n.lower() or "samples-private" in n.lower()]
    if bad_priv:
        raise RuntimeError(f"Private sample artifact in APK {apk_path}: {bad_priv}")


def wait_for_exactly_one_searchable_pdf(
    adb: Path,
    serial: str,
    before: set[str],
    out_dir: Path,
    timeout_s: float = 40.0,
) -> tuple[str, Path]:
    """Wait for Stage-2 searchable PDF and assert EXACTLY ONE new PDF was created."""
    deadline = time.monotonic() + timeout_s
    last_new: list[str] = []
    while time.monotonic() < deadline:
        now = list_pandashot_pdfs(adb, serial)
        new_files = sorted(now - before)
        last_new = new_files
        if len(new_files) > 1:
            raise RuntimeError(f"Expected exactly 1 new PDF per share, got {len(new_files)}: {new_files}")
        if len(new_files) == 1:
            name = new_files[0]
            local = out_dir / f"rel_{name}"
            r = adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{name}", str(local), check=False)
            if r.returncode == 0 and local.is_file() and local.stat().st_size > 100:
                try:
                    with pikepdf.open(local) as pdf:
                        if "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1"):
                            return name, local
                except Exception:
                    pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for Stage-2 searchable PDF in Airplane Mode (new={last_new})")


def main() -> int:
    """Run AT08 release audit."""
    print("=== AT08: Signed Release APK, Play-Ready Bundle & Full Release Audit ===")
    _, adb, aapt2, apksigner, readelf, android_cli = find_sdk_tools()

    # 1. Build & package signed release APK & AAB.
    pkg = run_cmd([str(REPO_ROOT / "scripts" / "package-android.sh")], cwd=REPO_ROOT, timeout=600)
    print(pkg.stdout.strip().splitlines()[-4:])
    if not RELEASE_APK.is_file() or not RELEASE_AAB.is_file():
        raise RuntimeError("Release APK or AAB missing after package-android.sh")
    apk_sha = hashlib.sha256(RELEASE_APK.read_bytes()).hexdigest()
    aab_sha = hashlib.sha256(RELEASE_AAB.read_bytes()).hexdigest()
    print(f"Release APK: {RELEASE_APK.stat().st_size:,} B, SHA-256={apk_sha}")
    print(f"Release AAB: {RELEASE_AAB.stat().st_size:,} B, SHA-256={aab_sha}")

    # 2. Verify APK signature.
    run_cmd([str(apksigner), "verify", "--verbose", str(RELEASE_APK)])
    print("apksigner verify PASS")

    # 3. Manifest audit (0 forbidden permissions, DebugTestActivity & TestSafDocumentsProvider ABSENT).
    perms_out = run_cmd([str(aapt2), "dump", "permissions", str(RELEASE_APK)]).stdout
    found_perms = re.findall(r"name='([^']+)'", perms_out)
    bad_perms = [p for p in found_perms if p in FORBIDDEN_PERMISSIONS]
    if bad_perms:
        raise RuntimeError(f"Forbidden permissions in release APK: {bad_perms}")
    xmltree = run_cmd([str(aapt2), "dump", "xmltree", str(RELEASE_APK), "--file", "AndroidManifest.xml"]).stdout
    for forbidden_comp in ("DebugTestActivity", "TestSafDocumentsProvider"):
        if forbidden_comp in xmltree:
            raise RuntimeError(f"{forbidden_comp} leaked into release APK manifest!")
    print(f"Release manifest audit PASS: perms={found_perms}, debug components absent")

    # 4. DEX bytecode audit (zero Play Services / Firebase / HTTP clients).
    with zipfile.ZipFile(RELEASE_APK, "r") as zf:
        dex_files = [n for n in zf.namelist() if re.fullmatch(r"classes\d*\.dex", n)]
        if not dex_files:
            raise RuntimeError("No classes*.dex found in release APK")
        for dex in dex_files:
            blob = zf.read(dex)
            for needle in FORBIDDEN_DEX_NEEDLES:
                if needle in blob:
                    raise RuntimeError(f"Forbidden class descriptor {needle!r} found in {dex}")
        print(f"DEX zero-network / zero-Play-Services audit PASS ({len(dex_files)} dex files scanned)")

        # 5. Bundled LICENSE and THIRD_PARTY.md check.
        apk_lic = zf.read("assets/LICENSE")
        apk_tp = zf.read("assets/THIRD_PARTY.md")
        if apk_lic != (REPO_ROOT / "LICENSE").read_bytes():
            raise RuntimeError("assets/LICENSE in release APK does not match repo LICENSE")
        if apk_tp != (REPO_ROOT / "THIRD_PARTY.md").read_bytes():
            raise RuntimeError("assets/THIRD_PARTY.md in release APK does not match repo THIRD_PARTY.md")
        print("Bundled LICENSE & THIRD_PARTY.md audit PASS")

        # 6. Extract every .so directly from release APK & check 16 KB alignment + NEEDED libs.
        so_entries = [n for n in zf.namelist() if n.startswith("lib/") and n.endswith(".so")]
        expected_sos = {
            "lib/arm64-v8a/libpandashot_core.so",
            "lib/arm64-v8a/libpandashot_ocr.so",
            "lib/armeabi-v7a/libpandashot_core.so",
            "lib/armeabi-v7a/libpandashot_ocr.so",
        }
        missing_sos = expected_sos - set(so_entries)
        if missing_sos:
            raise RuntimeError(f"Missing expected .so in release APK: {missing_sos}")
        with tempfile.TemporaryDirectory(prefix="ps_elf_") as td_elf:
            for entry in sorted(so_entries):
                out_so = Path(td_elf) / entry.replace("/", "_")
                out_so.write_bytes(zf.read(entry))
                ph = run_cmd([str(readelf), "-l", str(out_so)]).stdout
                for line in ph.splitlines():
                    if line.strip().startswith("LOAD"):
                        m = re.search(r"0x([0-9a-fA-F]+)\s*$", line.strip())
                        if not m or int(m.group(1), 16) < 16384:
                            raise RuntimeError(f"Release ELF < 16KB align in {entry}: {line}")
                if "libpandashot_" in entry:
                    dyn = run_cmd([str(readelf), "-d", str(out_so)]).stdout
                    needed = re.findall(r"Shared library:\s+\[([^\]]+)\]", dyn)
                    bad = [n for n in needed if n not in ALLOWED_ANDROID_LIBS]
                    if bad:
                        raise RuntimeError(f"Unexpected NEEDED libs in {entry}: {bad}")
        print(f"Release APK ELF 16KB & NEEDED audit PASS ({len(so_entries)} native libs verified)")

    # 7. Cleanliness audit + negative self-test.
    tracked_pdfs = run_cmd(["git", "ls-files", "*.pdf"], cwd=REPO_ROOT).stdout.strip()
    if tracked_pdfs:
        raise RuntimeError(f"PDF tracked in git: {tracked_pdfs}")
    audit_apk_cleanliness(RELEASE_APK)
    with tempfile.TemporaryDirectory(prefix="ps_neg_apk_") as td_neg:
        bad_apk = Path(td_neg) / "bad.apk"
        shutil.copy2(RELEASE_APK, bad_apk)
        with zipfile.ZipFile(bad_apk, "a") as zf:
            zf.writestr("assets/leaked_sample.pdf", b"%PDF-1.7\n%%EOF\n")
        try:
            audit_apk_cleanliness(bad_apk)
            raise RuntimeError("Negative cleanliness test failed: invented PDF in APK was not caught!")
        except RuntimeError as exc:
            if "Unexpected PDF" not in str(exc):
                raise
    print("Cleanliness & negative PDF self-test PASS")

    # 8. Airplane-Mode real release APK end-to-end test on target emulator.
    serial = get_serial(adb)
    sdk_int = get_sdk_int(adb, serial)
    adb_cmd(adb, serial, "uninstall", PACKAGE_NAME, check=False)
    adb_cmd(adb, serial, "install", str(RELEASE_APK), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at08_*")

    dump = adb_cmd(adb, serial, "shell", "dumpsys", "package", PACKAGE_NAME).stdout
    in_rt = False
    for line in dump.splitlines():
        if "runtime permissions:" in line:
            in_rt = True
            continue
        if in_rt:
            if line and not line.startswith("      "):
                in_rt = False
            elif "granted=true" in line:
                raise RuntimeError(f"Unexpected runtime permission on release APK: {line}")

    icc_bytes = DISPLAY_P3_ICC.read_bytes()
    set_airplane_mode(adb, serial, True)
    try:
        time.sleep(1.5)
        with tempfile.TemporaryDirectory(prefix="ps_at08_air_") as td:
            tmp = Path(td)
            img1 = Image.new("RGB", (1080, 2400), (20, 22, 26))
            d1 = ImageDraw.Draw(img1)
            f1 = ImageFont.truetype(FONT_PATH, 40)
            en_tr_lines = [
                "İstanbul çalışma dağıtım ışık öğrenci",
                "accurate offline searchable document capture",
                "örnek şeffaf üretim güneş bilgisayar",
                "clean vector text layer over original pixels",
                "sağlam hızlı belge yönetimi düzenleme",
                "every screenshot saved locally with zero cloud",
            ]
            for idx, line in enumerate(en_tr_lines):
                d1.text((70, 120 + idx * 90), line, fill=(242, 244, 246), font=f1)
            p1 = tmp / "airplane_p3.png"
            img1.save(p1, format="PNG", icc_profile=icc_bytes)

            before1 = list_pandashot_pdfs(adb, serial)
            uri1 = push_and_get_uri(adb, serial, p1, "ps_at08_airplane_p3.png")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri1, "-t", "image/png",
                "--eu", "android.intent.extra.STREAM", uri1,
                "--grant-read-uri-permission",
            )
            name1, pdf1 = wait_for_exactly_one_searchable_pdf(adb, serial, before1, tmp)
            with pikepdf.open(pdf1) as pdf:
                assert not pdf.check()
                im = pdf.pages[0].Resources.XObject["/Im0"]
                assert bytes(im.read_bytes()) == img1.tobytes()
                cs = im.get("/ColorSpace")
                assert isinstance(cs, pikepdf.Array) and bytes(cs[1].read_bytes()) == icc_bytes
                assert "3 Tr" in bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1")
            doc1 = pdfium.PdfDocument(str(pdf1))
            try:
                txt1 = unicodedata.normalize("NFC", doc1[0].get_textpage().get_text_range())
            finally:
                doc1.close()
            for word in ("İstanbul", "çalışma", "örnek", "şeffaf", "üretim", "accurate", "offline", "searchable"):
                if word not in txt1:
                    raise RuntimeError(f"Word {word!r} missing in Airplane-Mode release PDF: {txt1!r}")
            print(f"Airplane-Mode release APK [1080x2400 Display P3 EN+TR dark] PASS (API {sdk_int}): 1 PDF ({name1}), 0 diffs, ICC=536B")

            # Verify real Delete button on signed release APK too!
            w_prev = get_layout_windows(android_cli, serial)
            del_pos = find_node_center(w_prev, text="Delete")
            if del_pos is None:
                raise RuntimeError("Delete button not visible on release APK Preview screen")
            adb_cmd(adb, serial, "shell", "input", "tap", str(del_pos[0]), str(del_pos[1]))
            time.sleep(2.0)
            if sdk_int >= 30:
                trashed = list_trashed_pdfs(adb, serial)
                if not any(name1 in t for t in trashed):
                    raise RuntimeError(f"Release APK Delete did not trash {name1} on API {sdk_int}: {trashed}")
                print(f"Release APK real Delete -> Trash PASS (API {sdk_int})")
            else:
                if find_node_center(get_layout_windows(android_cli, serial), text="Delete permanently?") is None:
                    raise RuntimeError("Release APK Delete did not confirm on API 29")
                adb_cmd(adb, serial, "shell", "input", "keyevent", "4")
                time.sleep(1.0)
                print("Release APK real Delete -> confirm dialog PASS (API 29)")

            # 1080x5000 scrolling screenshot in Airplane Mode (exactly 1 new PDF).
            img2 = Image.new("RGB", (1080, 5000), (248, 248, 246))
            d2 = ImageDraw.Draw(img2)
            for row in range(20):
                d2.text((70, 100 + row * 120), "scrolling airplane mode release check", fill=(18, 20, 24), font=f1)
            p2 = tmp / "airplane_scroll.png"
            img2.save(p2, format="PNG")
            before2 = list_pandashot_pdfs(adb, serial)
            uri2 = push_and_get_uri(adb, serial, p2, "ps_at08_airplane_scroll.png")
            adb_cmd(
                adb, serial, "shell", "am", "start",
                "-n", f"{PACKAGE_NAME}/.MainActivity",
                "-a", "android.intent.action.SEND",
                "-d", uri2, "-t", "image/png",
                "--eu", "android.intent.extra.STREAM", uri2,
                "--grant-read-uri-permission",
            )
            name2, pdf2 = wait_for_exactly_one_searchable_pdf(adb, serial, before2, tmp)
            with pikepdf.open(pdf2) as pdf:
                assert not pdf.check()
                assert bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes()) == img2.tobytes()
            doc2 = pdfium.PdfDocument(str(pdf2))
            try:
                txt2 = doc2[0].get_textpage().get_text_range()
            finally:
                doc2.close()
            assert "scrolling" in txt2 and "airplane" in txt2
            print(f"Airplane-Mode release APK [1080x5000 scrolling] PASS (API {sdk_int}): 1 PDF ({name2}), 0 diffs, searchable")
    finally:
        set_airplane_mode(adb, serial, False)

    # 9. Desktop src-tauri & website safety check.
    tauri_res = run_cmd(["cargo", "test"], cwd=REPO_ROOT / "src-tauri")
    if "36 passed; 0 failed" not in tauri_res.stdout:
        raise RuntimeError(f"Desktop src-tauri cargo test failed:\n{tauri_res.stdout}\n{tauri_res.stderr}")
    idx_diff = run_cmd(["git", "diff", "--name-only", "index.html"], cwd=REPO_ROOT).stdout.strip()
    if idx_diff:
        raise RuntimeError(f"index.html was modified: {idx_diff}")
    print("Desktop src-tauri (36/36) & untouched index.html PASS")

    print("PASS: AT08 release audit passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
