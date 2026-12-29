"""WT02: Exact lossless PDF generation, ICC embedding, and Windows-safe naming."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata
import zlib

import pikepdf
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402

FIXTURES_DIR = wc.REPO_ROOT / "checks" / "fixtures" / "win_t02"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_profiles() -> tuple[bytes, bytes]:
    srgb_path = Path(r"C:\Windows\System32\spool\drivers\color\sRGB Color Space Profile.icm")
    srgb = srgb_path.read_bytes() if srgb_path.is_file() else wc.get_primary_icc_bytes()
    disp = wc.get_primary_icc_bytes() or srgb
    if not srgb:
        raise RuntimeError("No Windows ICC profile found on system.")
    return srgb, disp


def create_fixtures() -> dict[str, tuple[Path, float, bytes, bool]]:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    srgb_icc, disp_icc = load_profiles()
    fixtures: dict[str, tuple[Path, float, bytes, bool]] = {}

    # 1. 3024x1964 at 2x
    p_full = FIXTURES_DIR / "full_3024x1964.png"
    img_full = Image.new("RGB", (3024, 1964), (24, 30, 40))
    draw = ImageDraw.Draw(img_full)
    draw.rectangle((100, 100, 500, 500), fill=(18, 173, 229))
    draw.rectangle((600, 100, 1000, 500), fill=(229, 77, 18))
    draw.rectangle((2800, 1700, 3023, 1963), fill=(250, 210, 40))
    img_full.save(p_full, format="PNG", icc_profile=disp_icc)
    fixtures["full_3024x1964_2x"] = (p_full, 2.0, disp_icc, True)

    # 2. Odd size 1001x777 at 2x
    p_odd = FIXTURES_DIR / "odd_1001x777.png"
    img_odd = Image.new("RGB", (1001, 777), (240, 244, 248))
    draw = ImageDraw.Draw(img_odd)
    draw.rectangle((0, 0, 1000, 776), outline=(12, 68, 130), width=1)
    draw.rectangle((333, 222, 666, 555), fill=(200, 55, 95))
    img_odd.save(p_odd, format="PNG", icc_profile=srgb_icc)
    fixtures["odd_1001x777_2x"] = (p_odd, 2.0, srgb_icc, True)

    # 3. 1x scale 640x480
    p_1x = FIXTURES_DIR / "one_x_640x480.png"
    img_1x = Image.new("RGB", (640, 480), (15, 85, 60))
    draw = ImageDraw.Draw(img_1x)
    draw.ellipse((120, 80, 520, 400), fill=(250, 180, 30))
    img_1x.save(p_1x, format="PNG", icc_profile=srgb_icc)
    fixtures["one_x_640x480_1x"] = (p_1x, 1.0, srgb_icc, True)

    # 4. 1.5x scale (1920x1200 -> 1280x800 pt, matching Windows 150% DPI)
    p_15x = FIXTURES_DIR / "scale_150_960x600.png"
    img_15x = Image.new("RGB", (960, 600), (40, 50, 70))
    draw = ImageDraw.Draw(img_15x)
    draw.rectangle((15, 15, 945, 585), outline=(255, 220, 50), width=1)
    img_15x.save(p_15x, format="PNG", icc_profile=disp_icc)
    fixtures["scale_150_1_5x"] = (p_15x, 1.5, disp_icc, True)

    # 5. Smooth gradient
    p_grad = FIXTURES_DIR / "gradient_512x256.png"
    buf = bytearray(512 * 256 * 3)
    pos = 0
    for y_pos in range(256):
        for x_pos in range(512):
            buf[pos] = x_pos % 256
            buf[pos + 1] = y_pos
            buf[pos + 2] = (x_pos // 2 + y_pos) % 256
            pos += 3
    Image.frombytes("RGB", (512, 256), bytes(buf)).save(p_grad, format="PNG", icc_profile=srgb_icc)
    fixtures["gradient_2x"] = (p_grad, 2.0, srgb_icc, True)

    # 6. One-pixel lines
    p_lines = FIXTURES_DIR / "lines_512x256.png"
    img_lines = Image.new("RGB", (512, 256), (255, 255, 255))
    px = img_lines.load()
    for x_pos in range(512):
        for y_pos in range(256):
            if x_pos % 2 == 0 and y_pos < 80:
                px[x_pos, y_pos] = (0, 0, 0)
            elif y_pos % 2 == 0 and 80 <= y_pos < 160:
                px[x_pos, y_pos] = (220, 20, 40)
            elif x_pos == y_pos * 2:
                px[x_pos, y_pos] = (0, 120, 255)
    img_lines.save(p_lines, format="PNG", icc_profile=srgb_icc)
    fixtures["one_pixel_lines_2x"] = (p_lines, 2.0, srgb_icc, True)

    # 7. Opaque RGBA (alpha == 255 dropped cleanly to RGB)
    p_opaque = FIXTURES_DIR / "opaque_rgba_320x240.png"
    img_op = Image.new("RGBA", (320, 240), (33, 99, 188, 255))
    draw = ImageDraw.Draw(img_op)
    draw.rectangle((50, 50, 270, 190), fill=(244, 120, 17, 255))
    img_op.save(p_opaque, format="PNG", icc_profile=srgb_icc)
    fixtures["opaque_rgba_2x"] = (p_opaque, 2.0, srgb_icc, True)

    # 8. Real transparency RGBA (must be refused)
    p_trans = FIXTURES_DIR / "transparent_rgba_320x240.png"
    img_tr = Image.new("RGBA", (320, 240), (33, 99, 188, 255))
    img_tr.putpixel((10, 10), (33, 99, 188, 200))
    img_tr.save(p_trans, format="PNG", icc_profile=srgb_icc)
    fixtures["transparent_rgba_refused"] = (p_trans, 2.0, srgb_icc, False)

    return fixtures


def verify_pdf_exact(
    pdf_path: Path, source_rgb: Image.Image, expected_icc: bytes, scale: float
) -> tuple[bool, str]:
    with pikepdf.open(pdf_path) as pdf:
        problems = pdf.check()
        if problems:
            return False, f"pikepdf syntax problems: {problems}"
        if len(pdf.pages) != 1:
            return False, f"Expected 1 page, got {len(pdf.pages)}"
        page = pdf.pages[0]
        mb = [float(v) for v in page.MediaBox]
        exp_w = source_rgb.width / scale
        exp_h = source_rgb.height / scale
        if (
            abs(mb[0]) > 0.01
            or abs(mb[1]) > 0.01
            or abs((mb[2] - mb[0]) - exp_w) > 0.01
            or abs((mb[3] - mb[1]) - exp_h) > 0.01
        ):
            return False, f"MediaBox mismatch: got={mb}, exp=[0,0,{exp_w},{exp_h}]"

        xobjects = page.get("/Resources", {}).get("/XObject", {})
        img_name, img_obj = None, None
        for key, val in xobjects.items():
            if val.get("/Subtype") == pikepdf.Name("/Image"):
                img_name, img_obj = str(key), val
                break
        if img_obj is None or img_name is None:
            return False, "No image XObject found"
        if img_obj.get("/Filter") != pikepdf.Name("/FlateDecode"):
            return False, f"Expected /FlateDecode, got {img_obj.get('/Filter')}"
        if "/Decode" in img_obj:
            return False, "Unexpected /Decode entry"
        if int(img_obj.get("/BitsPerComponent", 0)) != 8:
            return False, f"Expected 8 bpc, got {img_obj.get('/BitsPerComponent')}"
        if int(img_obj.get("/Width", 0)) != source_rgb.width or int(img_obj.get("/Height", 0)) != source_rgb.height:
            return False, "Image dimensions mismatch"

        cs = img_obj.get("/ColorSpace")
        if not (isinstance(cs, pikepdf.Array) and len(cs) == 2 and cs[0] == pikepdf.Name("/ICCBased")):
            return False, f"Image /ColorSpace is not linked /ICCBased: {cs}"
        if bytes(cs[1].read_bytes()) != expected_icc:
            return False, "ICC bytes mismatch"

        raw_pixels = bytes(img_obj.read_bytes())
        exp_pixels = source_rgb.tobytes()
        if raw_pixels != exp_pixels:
            return False, "Raw pixel bytes differ"

        ops = list(pikepdf.parse_content_stream(page))
        found_matrix = None
        last_cm = None
        for operands, operator in ops:
            op = str(operator)
            if op == "cm" and len(operands) == 6:
                last_cm = [float(v) for v in operands]
            elif op == "Do" and len(operands) == 1 and str(operands[0]) == img_name:
                found_matrix = last_cm
                break
        exp_mat = [exp_w, 0.0, 0.0, exp_h, 0.0, 0.0]
        if found_matrix is None or any(abs(a - b) > 0.01 for a, b in zip(found_matrix, exp_mat)):
            return False, f"Matrix mismatch: got={found_matrix}, exp={exp_mat}"

    return True, f"{source_rgb.width}x{source_rgb.height} ({exp_w}x{exp_h}pt), 0 diffs"


def run_negative_self_tests(valid_pdf: Path, source_rgb: Image.Image, icc: bytes, scale: float) -> None:
    with tempfile.TemporaryDirectory(prefix="pandashot_wt02_neg_") as tmp_name:
        tmp = Path(tmp_name)

        bad_px = tmp / "bad_px.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            im = pdf.pages[0].Resources.XObject["/Im0"]
            data = bytearray(im.read_bytes())
            data[0] = (data[0] + 1) % 256
            im.write(zlib.compress(bytes(data)), filter=pikepdf.Name("/FlateDecode"))
            pdf.save(bad_px)
        if verify_pdf_exact(bad_px, source_rgb, icc, scale)[0]:
            raise RuntimeError("Negative test accepted 1-pixel change.")

        bad_jpg = tmp / "bad_jpg.pdf"
        jbuf = tmp / "tmp.jpg"
        source_rgb.save(jbuf, format="JPEG", quality=95)
        with pikepdf.open(valid_pdf) as pdf:
            im = pdf.pages[0].Resources.XObject["/Im0"]
            im.write(jbuf.read_bytes(), filter=pikepdf.Name("/DCTDecode"))
            pdf.save(bad_jpg)
        if verify_pdf_exact(bad_jpg, source_rgb, icc, scale)[0]:
            raise RuntimeError("Negative test accepted JPEG stream.")

        bad_icc = tmp / "bad_icc.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            pdf.pages[0].Resources.XObject["/Im0"]["/ColorSpace"] = pikepdf.Name("/DeviceRGB")
            pdf.save(bad_icc)
        if verify_pdf_exact(bad_icc, source_rgb, icc, scale)[0]:
            raise RuntimeError("Negative test accepted unlinked ICC.")

        bad_mat = tmp / "bad_mat.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            page = pdf.pages[0]
            content = page.Contents.read_bytes().replace(b" 0 0 cm", b" 1 0 cm", 1)
            page.Contents = pdf.make_stream(content)
            pdf.save(bad_mat)
        if verify_pdf_exact(bad_mat, source_rgb, icc, scale)[0]:
            raise RuntimeError("Negative test accepted shifted placement matrix.")
    print("Negative self-tests PASS: rejected 1 changed pixel, JPEG, unlinked ICC, shifted matrix.")


def run_naming_table_test(exe: Path, sample_png: Path) -> None:
    ts = "2026-12-27 19.49"
    cases = [
        ("a/b:c", f"a-b-c {ts}.pdf"),
        (r'a\b<c>d"e|f?g*h', f"a-b-c-d-e-f-g-h {ts}.pdf"),
        ("CON", f"CON_ {ts}.pdf"),
        ("nul.txt", f"nul_.txt {ts}.pdf"),
        ("Com1", f"Com1_ {ts}.pdf"),
        ("trailing...  ", f"trailing {ts}.pdf"),
        (unicodedata.normalize("NFC", "İstanbul çağrı"), f"İstanbul çağrı {ts}.pdf"),
        (unicodedata.normalize("NFD", "İstanbul çağrı"), f"İstanbul çağrı {ts} 2.pdf"),
        (".hidden", f"hidden {ts}.pdf"),
        ("   ", f"Image {ts}.pdf"),
        ("a" * 300, f"{'a' * 120} {ts}.pdf"),
        ("😀" * 300, f"{'😀' * 50} {ts}.pdf"),
        ("DupTest", f"DupTest {ts}.pdf"),
        ("DupTest", f"DupTest {ts} 2.pdf"),
        ("DupTest", f"DupTest {ts} 3.pdf"),
    ]
    with tempfile.TemporaryDirectory(prefix="pandashot_wt02_names_") as tmp_name:
        out_dir = Path(tmp_name)
        saved_hashes: dict[Path, str] = {}
        for title, expected_name in cases:
            st_file = out_dir / "status.json"
            subprocess.run(
                [
                    str(exe),
                    "--image",
                    str(sample_png),
                    "--scale",
                    "2",
                    "--out",
                    str(out_dir),
                    "--title",
                    title,
                    "--timestamp",
                    ts,
                    "--status-file",
                    str(st_file),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            st = json.loads(st_file.read_text(encoding="utf-8"))
            st_file.unlink()
            actual = Path(st["pdf_path"])
            if actual.name != expected_name:
                raise RuntimeError(f"Name mismatch for {title!r}: got={actual.name!r}, exp={expected_name!r}")
            if len(actual.name.encode("utf-8")) > 255:
                raise RuntimeError(f"Filename > 255 UTF-8 bytes: {actual.name}")
            saved_hashes[actual] = sha256_file(actual)

        for path, orig in saved_hashes.items():
            if sha256_file(path) != orig:
                raise RuntimeError(f"Existing file hash changed: {path}")
    print(f"Windows naming table PASS: {len(cases)}/{len(cases)} exact names, 0 overwrites.")


def main() -> int:
    print("=== WT02: Exact PDF from image and Windows-safe naming ===")
    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Executable not found: {exe}")

    fixtures = create_fixtures()
    first_pdf, first_src, first_icc, first_scale = None, None, b"", 2.0

    with tempfile.TemporaryDirectory(prefix="pandashot_wt02_") as tmp_name:
        out_root = Path(tmp_name)
        for name, (png_path, scale, exp_icc, expect_ok) in fixtures.items():
            case_dir = out_root / name
            case_dir.mkdir(parents=True, exist_ok=True)
            st_file = case_dir / "status.json"
            proc = subprocess.run(
                [
                    str(exe),
                    "--image",
                    str(png_path),
                    "--scale",
                    str(scale),
                    "--out",
                    str(case_dir),
                    "--title",
                    name,
                    "--status-file",
                    str(st_file),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            pdfs = list(case_dir.glob("*.pdf"))
            if not expect_ok:
                if proc.returncode == 0 or pdfs:
                    raise RuntimeError(f"Fixture {name} should have been refused")
                print(f"  {name}: REFUSED cleanly (rc={proc.returncode})")
                continue
            if proc.returncode != 0 or len(pdfs) != 1:
                raise RuntimeError(f"Fixture {name} failed: rc={proc.returncode} {proc.stderr}")
            with Image.open(png_path) as im:
                src_rgb = im.convert("RGB")
            ok, msg = verify_pdf_exact(pdfs[0], src_rgb, exp_icc, scale)
            if not ok:
                raise RuntimeError(f"Fixture {name} invalid: {msg}")
            print(f"  {name}: PASS ({msg})")
            if first_pdf is None:
                first_pdf, first_src, first_icc, first_scale = pdfs[0], src_rgb, exp_icc, scale

        assert first_pdf is not None and first_src is not None
        run_negative_self_tests(first_pdf, first_src, first_icc, first_scale)

    run_naming_table_test(exe, fixtures["one_x_640x480_1x"][0])
    print("PASS: WT02 exact PDF and Windows-safe naming checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
