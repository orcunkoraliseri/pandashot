"""T02 verification: exact lossless PDF generation, ICC embedding, and safe naming."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unicodedata
import zlib

import pikepdf
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "checks" / "fixtures" / "t02"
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
P3_ICC_PATH = Path("/System/Library/ColorSync/Profiles/Display P3.icc")


def get_app_binary() -> Path:
    """Return path to the main executable inside PandaShot.app.

    Returns:
        Path to the Mach-O executable.
    """
    override = os.environ.get("PANDASHOT_APP", "").strip()
    app = Path(override) if override else DEFAULT_APP
    with (app / "Contents" / "Info.plist").open("rb") as handle:
        exec_name = str(plistlib.load(handle)["CFBundleExecutable"])
    return app / "Contents" / "MacOS" / exec_name


def sha256_file(path: Path) -> str:
    """Compute lowercase SHA-256 hex digest of path.

    Args:
        path: File path to hash.

    Returns:
        Hex digest string.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_icc(path: Path) -> bytes:
    """Read raw ICC profile bytes from a system profile path.

    Args:
        path: Path to an `.icc` file.

    Returns:
        Raw ICC bytes.
    """
    return path.read_bytes()


def create_fixtures() -> dict[str, tuple[Path, float, bytes, bool]]:
    """Generate invented PNG fixtures for T02.

    Returns:
        Mapping of fixture name to (path, scale, expected_icc_bytes, expect_ok).
    """
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    srgb_icc = load_icc(SRGB_ICC_PATH)
    p3_icc = load_icc(P3_ICC_PATH) if P3_ICC_PATH.is_file() else srgb_icc
    fixtures: dict[str, tuple[Path, float, bytes, bool]] = {}

    # 1. 3024x1964 at 2x (full Retina screen size).
    p_full = FIXTURES_DIR / "full_3024x1964.png"
    img_full = Image.new("RGB", (3024, 1964), (24, 30, 40))
    draw = ImageDraw.Draw(img_full)
    draw.rectangle((100, 100, 500, 500), fill=(18, 173, 229))
    draw.rectangle((600, 100, 1000, 500), fill=(229, 77, 18))
    draw.rectangle((2800, 1700, 3023, 1963), fill=(250, 210, 40))
    img_full.save(p_full, format="PNG", icc_profile=p3_icc)
    fixtures["full_3024x1964_2x"] = (p_full, 2.0, p3_icc, True)

    # 2. Odd size 1001x777 at 2x.
    p_odd = FIXTURES_DIR / "odd_1001x777.png"
    img_odd = Image.new("RGB", (1001, 777), (240, 244, 248))
    draw = ImageDraw.Draw(img_odd)
    draw.rectangle((0, 0, 1000, 776), outline=(12, 68, 130), width=1)
    draw.rectangle((333, 222, 666, 555), fill=(200, 55, 95))
    img_odd.save(p_odd, format="PNG", icc_profile=srgb_icc)
    fixtures["odd_1001x777_2x"] = (p_odd, 2.0, srgb_icc, True)

    # 3. 1x scale 640x480.
    p_1x = FIXTURES_DIR / "one_x_640x480.png"
    img_1x = Image.new("RGB", (640, 480), (15, 85, 60))
    draw = ImageDraw.Draw(img_1x)
    draw.ellipse((120, 80, 520, 400), fill=(250, 180, 30))
    img_1x.save(p_1x, format="PNG", icc_profile=srgb_icc)
    fixtures["one_x_640x480_1x"] = (p_1x, 1.0, srgb_icc, True)

    # 4. Smooth gradient.
    p_grad = FIXTURES_DIR / "gradient_512x256.png"
    buf = bytearray(512 * 256 * 3)
    pos = 0
    for y_pos in range(256):
        for x_pos in range(512):
            buf[pos] = x_pos % 256
            buf[pos + 1] = y_pos
            buf[pos + 2] = (x_pos // 2 + y_pos) % 256
            pos += 3
    Image.frombytes("RGB", (512, 256), bytes(buf)).save(
        p_grad, format="PNG", icc_profile=srgb_icc
    )
    fixtures["gradient_2x"] = (p_grad, 2.0, srgb_icc, True)

    # 5. One-pixel lines.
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

    # 6. Display P3 profile.
    p_p3 = FIXTURES_DIR / "display_p3_400x300.png"
    img_p3 = Image.new("RGB", (400, 300), (255, 40, 120))
    draw = ImageDraw.Draw(img_p3)
    draw.rectangle((40, 40, 360, 260), fill=(0, 220, 180))
    img_p3.save(p_p3, format="PNG", icc_profile=p3_icc)
    fixtures["display_p3_2x"] = (p_p3, 2.0, p3_icc, True)

    # 7. Opaque RGBA (all alpha == 255 -> dropped to RGB).
    p_opaque = FIXTURES_DIR / "opaque_rgba_320x240.png"
    img_op = Image.new("RGBA", (320, 240), (33, 99, 188, 255))
    draw = ImageDraw.Draw(img_op)
    draw.rectangle((50, 50, 270, 190), fill=(244, 120, 17, 255))
    img_op.save(p_opaque, format="PNG", icc_profile=srgb_icc)
    fixtures["opaque_rgba_2x"] = (p_opaque, 2.0, srgb_icc, True)

    # 8. Real transparency RGBA (must be refused).
    p_trans = FIXTURES_DIR / "transparent_rgba_320x240.png"
    img_tr = Image.new("RGBA", (320, 240), (33, 99, 188, 255))
    img_tr.putpixel((10, 10), (33, 99, 188, 200))
    img_tr.save(p_trans, format="PNG", icc_profile=srgb_icc)
    fixtures["transparent_rgba_refused"] = (p_trans, 2.0, srgb_icc, False)

    return fixtures


def verify_pdf_exact(
    pdf_path: Path,
    source_rgb: Image.Image,
    expected_icc: bytes,
    scale: float,
) -> tuple[bool, str]:
    """Verify exact lossless pixel stream, ICC link, page size, matrix, and syntax.

    Args:
        pdf_path: Path to the generated PDF.
        source_rgb: Expected RGB source image.
        expected_icc: Expected raw ICC profile bytes.
        scale: Source scale factor (pixels per point).

    Returns:
        Tuple of (is_valid, diagnostic_message).
    """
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
            return (
                False,
                f"MediaBox mismatch: got={mb}, expected=[0, 0, {exp_w}, {exp_h}]",
            )

        resources = page.get("/Resources", {})
        xobjects = resources.get("/XObject", {})
        img_name = None
        img_obj = None
        for key, val in xobjects.items():
            if val.get("/Subtype") == pikepdf.Name("/Image"):
                img_name = str(key)
                img_obj = val
                break
        if img_obj is None or img_name is None:
            return False, "No image XObject found on page"

        if img_obj.get("/Filter") != pikepdf.Name("/FlateDecode"):
            return False, f"Expected /FlateDecode filter, got {img_obj.get('/Filter')}"
        if "/Decode" in img_obj:
            return False, f"Unexpected /Decode entry: {img_obj.get('/Decode')}"
        if int(img_obj.get("/BitsPerComponent", 0)) != 8:
            return False, f"Expected 8 bpc, got {img_obj.get('/BitsPerComponent')}"
        if int(img_obj.get("/Width", 0)) != source_rgb.width:
            return False, f"Width mismatch: {img_obj.get('/Width')}"
        if int(img_obj.get("/Height", 0)) != source_rgb.height:
            return False, f"Height mismatch: {img_obj.get('/Height')}"

        cs = img_obj.get("/ColorSpace")
        if not (
            isinstance(cs, pikepdf.Array)
            and len(cs) == 2
            and cs[0] == pikepdf.Name("/ICCBased")
        ):
            return False, f"Image /ColorSpace is not linked /ICCBased: {cs}"
        icc_stream = cs[1]
        pdf_icc = bytes(icc_stream.read_bytes())
        if pdf_icc != expected_icc:
            return (
                False,
                f"ICC byte mismatch: pdf={len(pdf_icc)}B, src={len(expected_icc)}B",
            )

        raw_pixels = bytes(img_obj.read_bytes())
        exp_pixels = source_rgb.tobytes()
        if raw_pixels != exp_pixels:
            diff_pos = next(
                (i for i, (a, b) in enumerate(zip(raw_pixels, exp_pixels)) if a != b),
                -1,
            )
            return (
                False,
                f"Raw pixel mismatch: len pdf={len(raw_pixels)} src={len(exp_pixels)} "
                f"first_byte_diff={diff_pos}",
            )

        # Verify exact placement matrix wrapping /Im0 Do.
        ops = list(pikepdf.parse_content_stream(page))
        found_matrix: list[float] | None = None
        last_cm: list[float] | None = None
        for operands, operator in ops:
            op_name = str(operator)
            if op_name == "cm" and len(operands) == 6:
                last_cm = [float(v) for v in operands]
            elif op_name == "Do" and len(operands) == 1 and str(operands[0]) == img_name:
                found_matrix = last_cm
                break
        if found_matrix is None:
            return False, f"No cm matrix found before {img_name} Do"
        exp_mat = [exp_w, 0.0, 0.0, exp_h, 0.0, 0.0]
        if any(abs(a - b) > 0.01 for a, b in zip(found_matrix, exp_mat)):
            return False, f"Matrix mismatch: got={found_matrix}, exp={exp_mat}"

    return True, f"{source_rgb.width}x{source_rgb.height} ({exp_w}x{exp_h}pt), 0 diffs"


def run_negative_self_tests(valid_pdf: Path, source_rgb: Image.Image, icc: bytes, scale: float) -> None:
    """Prove verify_pdf_exact rejects pixel, JPEG, ICC, and matrix tampering."""
    with tempfile.TemporaryDirectory(prefix="pandashot_t02_neg_") as tmp_name:
        tmp = Path(tmp_name)

        # 1. One changed pixel.
        bad_px = tmp / "bad_px.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            im = pdf.pages[0].Resources.XObject["/Im0"]
            data = bytearray(im.read_bytes())
            data[0] = (data[0] + 1) % 256
            im.write(zlib.compress(bytes(data)), filter=pikepdf.Name("/FlateDecode"))
            pdf.save(bad_px)
        ok, _ = verify_pdf_exact(bad_px, source_rgb, icc, scale)
        if ok:
            raise RuntimeError("Negative test accepted 1-pixel change.")

        # 2. JPEG (/DCTDecode) version.
        bad_jpg = tmp / "bad_jpg.pdf"
        jpeg_buf = tmp / "tmp.jpg"
        source_rgb.save(jpeg_buf, format="JPEG", quality=95)
        with pikepdf.open(valid_pdf) as pdf:
            im = pdf.pages[0].Resources.XObject["/Im0"]
            im.write(jpeg_buf.read_bytes(), filter=pikepdf.Name("/DCTDecode"))
            pdf.save(bad_jpg)
        ok, _ = verify_pdf_exact(bad_jpg, source_rgb, icc, scale)
        if ok:
            raise RuntimeError("Negative test accepted JPEG image stream.")

        # 3. Unlinked ICC profile (switched to /DeviceRGB).
        bad_icc = tmp / "bad_icc.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            im = pdf.pages[0].Resources.XObject["/Im0"]
            im["/ColorSpace"] = pikepdf.Name("/DeviceRGB")
            pdf.save(bad_icc)
        ok, _ = verify_pdf_exact(bad_icc, source_rgb, icc, scale)
        if ok:
            raise RuntimeError("Negative test accepted unlinked ICC profile.")

        # 4. Shifted placement matrix.
        bad_mat = tmp / "bad_mat.pdf"
        with pikepdf.open(valid_pdf) as pdf:
            page = pdf.pages[0]
            content = page.Contents.read_bytes().replace(b" 0 0 cm", b" 1 0 cm", 1)
            page.Contents = pdf.make_stream(content)
            pdf.save(bad_mat)
        ok, _ = verify_pdf_exact(bad_mat, source_rgb, icc, scale)
        if ok:
            raise RuntimeError("Negative test accepted shifted placement matrix.")

    print(
        "Negative self-tests PASS: rejected 1 changed pixel, JPEG stream, "
        "unlinked ICC profile, and shifted placement matrix."
    )


def run_naming_table_test(bin_path: Path, sample_png: Path) -> None:
    """Verify exact naming rules and non-overwrite via CLI."""
    ts = "2026-12-26 19.49"
    cases = [
        ("a/b:c", "a-b-c 2026-12-26 19.49.pdf"),
        (unicodedata.normalize("NFC", "İstanbul çağrı"), "İstanbul çağrı 2026-12-26 19.49.pdf"),
        (unicodedata.normalize("NFD", "İstanbul çağrı"), "İstanbul çağrı 2026-12-26 19.49 2.pdf"),
        (".hidden", "hidden 2026-12-26 19.49.pdf"),
        ("   ", "Image 2026-12-26 19.49.pdf"),
        ("a" * 300, f"{'a' * 120} 2026-12-26 19.49.pdf"),
        ("😀" * 300, f"{'😀' * 50} 2026-12-26 19.49.pdf"),
        ("DupTest", "DupTest 2026-12-26 19.49.pdf"),
        ("DupTest", "DupTest 2026-12-26 19.49 2.pdf"),
        ("DupTest", "DupTest 2026-12-26 19.49 3.pdf"),
    ]
    with tempfile.TemporaryDirectory(prefix="pandashot_t02_names_") as tmp_name:
        out_dir = Path(tmp_name)
        saved_hashes: dict[Path, str] = {}
        for title, expected_name in cases:
            if len(expected_name.encode("utf-8")) > 255:
                raise RuntimeError(f"Expected name > 255 bytes: {expected_name}")
            status_file = out_dir / "status.json"
            proc = subprocess.run(
                [
                    str(bin_path),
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
                    str(status_file),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            _ = proc
            st = json.loads(status_file.read_text(encoding="utf-8"))
            status_file.unlink()
            actual_path = Path(st["pdf_path"])
            if actual_path.name != expected_name:
                raise RuntimeError(
                    f"Name mismatch for {title!r}: got={actual_path.name!r}, "
                    f"expected={expected_name!r}"
                )
            if len(actual_path.name.encode("utf-8")) > 255:
                raise RuntimeError(f"Filename > 255 bytes: {actual_path.name}")
            saved_hashes[actual_path] = sha256_file(actual_path)

        # Ensure earlier existing files were never modified.
        for path, orig_hash in saved_hashes.items():
            if sha256_file(path) != orig_hash:
                raise RuntimeError(f"Existing file hash changed: {path}")
    print(f"Naming table PASS: {len(cases)}/{len(cases)} exact names, 0 overwrites.")


def main() -> int:
    """Run all T02 checks."""
    print("=== T02: Exact PDF from image and safe naming ===")
    bin_path = get_app_binary()
    if not bin_path.is_file():
        raise RuntimeError(f"App binary not found: {bin_path}")

    fixtures = create_fixtures()
    first_valid_pdf: Path | None = None
    first_valid_src: Image.Image | None = None
    first_valid_icc = b""
    first_valid_scale = 2.0

    with tempfile.TemporaryDirectory(prefix="pandashot_t02_out_") as tmp_name:
        out_root = Path(tmp_name)
        for name, (png_path, scale, exp_icc, expect_ok) in fixtures.items():
            case_dir = out_root / name
            case_dir.mkdir(parents=True, exist_ok=True)
            status_file = case_dir / "status.json"
            proc = subprocess.run(
                [
                    str(bin_path),
                    "--image",
                    str(png_path),
                    "--scale",
                    str(scale),
                    "--out",
                    str(case_dir),
                    "--title",
                    name,
                    "--status-file",
                    str(status_file),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            pdfs = list(case_dir.glob("*.pdf"))
            if not expect_ok:
                if proc.returncode == 0 or pdfs:
                    raise RuntimeError(
                        f"Fixture {name} should have been refused "
                        f"(rc={proc.returncode}, pdfs={pdfs})"
                    )
                print(f"  {name}: REFUSED cleanly (rc={proc.returncode})")
                continue

            if proc.returncode != 0 or len(pdfs) != 1:
                raise RuntimeError(
                    f"Fixture {name} failed: rc={proc.returncode}, "
                    f"pdfs={pdfs}, stderr={proc.stderr}"
                )
            with Image.open(png_path) as im:
                src_rgb = im.convert("RGB")
            ok, msg = verify_pdf_exact(pdfs[0], src_rgb, exp_icc, scale)
            if not ok:
                raise RuntimeError(f"Fixture {name} PDF invalid: {msg}")
            print(f"  {name}: PASS ({msg})")

            if first_valid_pdf is None:
                first_valid_pdf = pdfs[0]
                first_valid_src = src_rgb
                first_valid_icc = exp_icc
                first_valid_scale = scale

        assert first_valid_pdf is not None and first_valid_src is not None
        run_negative_self_tests(
            first_valid_pdf, first_valid_src, first_valid_icc, first_valid_scale
        )

    run_naming_table_test(bin_path, fixtures["one_x_640x480_1x"][0])
    print("PASS: T02 exact PDF and safe naming checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
