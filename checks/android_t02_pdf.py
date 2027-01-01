"""AT02: Verify exact lossless PDFs from PNG/JPEG/WebP (P3, sRGB, CMYK), ICC, 14,400 pt clamp, naming, and negative self-tests."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import struct
import tempfile
import unicodedata

import pikepdf
from PIL import Image, ImageCms, ImageDraw, ImageOps

from android_test_helpers import (
    PACKAGE_NAME,
    adb_cmd,
    clean_pandashot_dir,
    clear_debug_result,
    find_sdk_tools,
    get_pandashot_dir,
    get_serial,
    push_and_get_uri,
    push_debug_file,
    run_cmd,
    wait_for_debug_result,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = REPO_ROOT / "android"
APK_PATH = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
DISPLAY_P3_ICC = Path("/System/Library/ColorSync/Profiles/Display P3.icc")
SRGB_ICC = Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc")
CMYK_ICC = Path("/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc")


def run_pdf_fixture(
    adb: Path,
    serial: str,
    local_img: Path,
    run_id: str,
    *,
    mime: str = "image/png",
    scale: float = 3.0,
    title: str = "Screen",
    timestamp: str = "2026-12-31 18.30",
    out_dir: Path,
    timeout_s: float = 60.0,
) -> tuple[dict[str, object], Path | None]:
    """Push image, invoke DebugTestActivity pdf mode, and pull resulting PDF."""
    ext = local_img.suffix or ".png"
    uri = push_and_get_uri(adb, serial, local_img, f"ps_at02_{run_id}{ext}")
    clear_debug_result(adb, serial, run_id)
    adb_cmd(
        adb,
        serial,
        "shell",
        "am",
        "start",
        "-n",
        f"{PACKAGE_NAME}/.DebugTestActivity",
        "-d",
        uri,
        "-t",
        mime,
        "--grant-read-uri-permission",
        "--es",
        "mode",
        "pdf",
        "--es",
        "run_id",
        run_id,
        "--es",
        "scale",
        str(scale),
        "--es",
        "title",
        shlex.quote(title),
        "--es",
        "timestamp",
        shlex.quote(timestamp),
    )
    res = wait_for_debug_result(adb, serial, run_id, out_dir, timeout_s=timeout_s)
    if not res.get("ok"):
        return res, None
    name = str(res["display_name"])
    local_pdf = out_dir / f"{run_id}_{name}"
    adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{name}", str(local_pdf))
    return res, local_pdf


def build_p3_unusual_table_icc() -> bytes:
    """Build a valid RGB ICC with Display P3 primaries and an unusual 64-entry S-curve curv LUT."""
    header = bytearray(128)
    header[12:16] = b"mntr"
    header[16:20] = b"RGB "
    header[20:24] = b"XYZ "
    header[36:40] = b"acsp"
    header[68:80] = struct.pack(">iii", int(0.9642 * 65536), 65536, int(0.8249 * 65536))

    def xyz_tag(x: float, y: float, z: float) -> bytes:
        return b"XYZ " + struct.pack(">iiii", 0, int(x * 65536), int(y * 65536), int(z * 65536))

    lut_vals = []
    for i in range(64):
        x = i / 63.0
        # Non-sRGB strong S-curve that diverges widely from sRGB EOTF.
        y = 0.08 * ((x * 2.0) ** 3.8) if x < 0.5 else 1.0 - 0.08 * (((1.0 - x) * 2.0) ** 3.8)
        lut_vals.append(max(0, min(65535, int(round(y * 65535)))))
    curv_tag = b"curv" + struct.pack(">II", 0, len(lut_vals)) + struct.pack(f">{len(lut_vals)}H", *lut_vals)
    wtpt = xyz_tag(0.9642, 1.0, 0.8249)
    tags = [
        (b"wtpt", wtpt),
        (b"rXYZ", xyz_tag(0.5151, 0.2412, -0.0011)),
        (b"gXYZ", xyz_tag(0.2920, 0.6922, 0.0419)),
        (b"bXYZ", xyz_tag(0.1571, 0.0666, 0.7841)),
        (b"rTRC", curv_tag),
        (b"gTRC", curv_tag),
        (b"bTRC", curv_tag),
    ]
    out = bytearray(header)
    out += struct.pack(">I", len(tags))
    offset = 128 + 4 + len(tags) * 12
    for sig, payload in tags:
        out += sig + struct.pack(">II", offset, len(payload))
        offset += (len(payload) + 3) & ~3
    for _, payload in tags:
        out += payload
        pad = ((len(payload) + 3) & ~3) - len(payload)
        if pad:
            out += b"\x00" * pad
    struct.pack_into(">I", out, 0, len(out))
    return bytes(out)


def verify_exact_pdf(
    pdf_path: Path,
    ref_img: Image.Image | None,
    ref_icc: bytes | None,
    *,
    exp_w_pt: float,
    exp_h_pt: float,
    max_channel_diff: int = 0,
    expect_device_rgb: bool = False,
) -> int:
    """Validate PDF syntax, MediaBox, cm matrix, /FlateDecode, ICC, and pixels."""
    with pikepdf.open(pdf_path) as pdf:
        problems = pdf.check()
        if problems:
            raise RuntimeError(f"pikepdf syntax problems: {problems}")
        if len(pdf.pages) != 1:
            raise RuntimeError(f"Expected 1 page, got {len(pdf.pages)}")
        page = pdf.pages[0]
        mb = [float(v) for v in page.MediaBox]
        pw, ph = mb[2] - mb[0], mb[3] - mb[1]
        if abs(pw - exp_w_pt) > 0.02 or abs(ph - exp_h_pt) > 0.02:
            raise RuntimeError(f"MediaBox mismatch: got {pw:.3f}x{ph:.3f}, exp {exp_w_pt:.3f}x{exp_h_pt:.3f}")

        content = bytes(page.Contents.read_bytes()).decode("latin1")
        cm_match = re.search(r"([0-9.eE+-]+)\s+0\s+0\s+([0-9.eE+-]+)\s+0\s+0\s+cm", content)
        if not cm_match:
            raise RuntimeError(f"Missing exact placement cm matrix in content stream:\n{content[:200]}")
        cm_w, cm_h = float(cm_match.group(1)), float(cm_match.group(2))
        if abs(cm_w - pw) > 0.02 or abs(cm_h - ph) > 0.02:
            raise RuntimeError(f"Placement matrix mismatch: cm={cm_w}x{cm_h} vs MediaBox={pw}x{ph}")

        im = page.Resources.XObject["/Im0"]
        if im.get("/Filter") != pikepdf.Name("/FlateDecode"):
            raise RuntimeError(f"Unexpected image filter: {im.get('/Filter')}")
        if "/Decode" in im:
            raise RuntimeError(f"Unexpected /Decode entry: {im.get('/Decode')}")

        cs = im.get("/ColorSpace")
        if expect_device_rgb:
            if cs != pikepdf.Name("/DeviceRGB"):
                raise RuntimeError(f"Expected /DeviceRGB (non-RGB ICC dropped), got {cs!r}")
        elif ref_icc:
            if not (isinstance(cs, pikepdf.Array) and cs[0] == pikepdf.Name("/ICCBased")):
                raise RuntimeError(f"Expected /ICCBased ColorSpace, got {cs}")
            pdf_icc = bytes(cs[1].read_bytes())
            if pdf_icc != ref_icc:
                raise RuntimeError(f"ICC mismatch: pdf={len(pdf_icc)}B vs ref={len(ref_icc)}B")

        worst = 0
        if ref_img is not None:
            raw_px = bytes(im.read_bytes())
            ref_px = ref_img.convert("RGB").tobytes()
            if len(raw_px) != len(ref_px):
                raise RuntimeError(f"Pixel length mismatch: pdf={len(raw_px)}B vs ref={len(ref_px)}B")
            if max_channel_diff == 0:
                if raw_px != ref_px:
                    worst = max(abs(a - b) for a, b in zip(raw_px, ref_px))
                    raise RuntimeError(f"Pixel mismatch: max_channel_diff={worst} (expected 0)")
            else:
                worst = max(abs(a - b) for a, b in zip(raw_px, ref_px))
                if worst > max_channel_diff:
                    raise RuntimeError(
                        f"Pixel channel diff too high: got {worst}, max allowed {max_channel_diff}"
                    )
        return worst


def run_negative_self_tests(valid_pdf: Path, ref_img: Image.Image, icc_bytes: bytes, tmp: Path) -> None:
    """Confirm verifier catches pixel mutations, /DCTDecode, dropped ICC, and shifted cm."""
    bad_img = ref_img.copy()
    r, g, b = bad_img.getpixel((10, 10))
    bad_img.putpixel((10, 10), ((r + 1) % 256, g, b))
    try:
        verify_exact_pdf(valid_pdf, bad_img, icc_bytes, exp_w_pt=ref_img.width / 3.0, exp_h_pt=ref_img.height / 3.0)
        raise RuntimeError("Negative test 1 failed: 1-pixel change was not caught")
    except RuntimeError as exc:
        if "Pixel mismatch" not in str(exc):
            raise

    dct_pdf = tmp / "neg_dct.pdf"
    jpg_buf = io.BytesIO()
    ref_img.convert("RGB").save(jpg_buf, format="JPEG", quality=92)
    with pikepdf.open(valid_pdf) as pdf:
        pdf.pages[0].Resources.XObject["/Im0"].write(jpg_buf.getvalue(), filter=pikepdf.Name("/DCTDecode"))
        pdf.save(dct_pdf)
    try:
        verify_exact_pdf(dct_pdf, ref_img, icc_bytes, exp_w_pt=ref_img.width / 3.0, exp_h_pt=ref_img.height / 3.0)
        raise RuntimeError("Negative test 2 failed: /DCTDecode was not caught")
    except RuntimeError as exc:
        if "Unexpected image filter" not in str(exc):
            raise

    no_icc_pdf = tmp / "neg_no_icc.pdf"
    with pikepdf.open(valid_pdf) as pdf:
        pdf.pages[0].Resources.XObject["/Im0"]["/ColorSpace"] = pikepdf.Name("/DeviceRGB")
        pdf.save(no_icc_pdf)
    try:
        verify_exact_pdf(no_icc_pdf, ref_img, icc_bytes, exp_w_pt=ref_img.width / 3.0, exp_h_pt=ref_img.height / 3.0)
        raise RuntimeError("Negative test 3 failed: unlinked ICC was not caught")
    except RuntimeError as exc:
        if "/ICCBased" not in str(exc):
            raise

    shift_pdf = tmp / "neg_shift.pdf"
    with pikepdf.open(valid_pdf) as pdf:
        c = bytes(pdf.pages[0].Contents.read_bytes()).decode("latin1").replace(" 0 0 cm", " 5 0 cm")
        pdf.pages[0].Contents = pdf.make_stream(c.encode("latin1"))
        pdf.save(shift_pdf)
    try:
        verify_exact_pdf(shift_pdf, ref_img, icc_bytes, exp_w_pt=ref_img.width / 3.0, exp_h_pt=ref_img.height / 3.0)
        raise RuntimeError("Negative test 4 failed: shifted cm matrix was not caught")
    except RuntimeError as exc:
        if "placement cm matrix" not in str(exc):
            raise
    print("Negative self-tests PASS: 1-pixel mutation, /DCTDecode, unlinked ICC, and shifted cm all caught")


def main() -> int:
    """Run AT02 verification."""
    print("=== AT02: Exact PDF & safe naming on Android ===")
    run_cmd([str(REPO_ROOT / "scripts" / "build-rust-android.sh")], cwd=REPO_ROOT)
    run_cmd(["./gradlew", "--no-daemon", "testDebugUnitTest", "assembleDebug"], cwd=ANDROID_DIR)

    _, adb, _, _, _, _ = find_sdk_tools()
    serial = get_serial(adb)
    adb_cmd(adb, serial, "install", "-r", str(APK_PATH), timeout=120)
    clean_pandashot_dir(adb, serial, "/sdcard/Pictures/ps_at02_*")

    icc_p3 = DISPLAY_P3_ICC.read_bytes()
    icc_srgb = SRGB_ICC.read_bytes()
    icc_cmyk = CMYK_ICC.read_bytes()

    with tempfile.TemporaryDirectory(prefix="pandashot_at02_") as td:
        tmp = Path(td)

        # Fixture 1+5: 1080x2400 phone PNG + Display P3 ICC.
        img1 = Image.new("RGB", (1080, 2400))
        px = img1.load()
        for y in range(2400):
            g = (y * 255) // 2399
            for x in range(1080):
                px[x, y] = ((x * 255) // 1079, g, (x ^ y) & 0xFF)
        ImageDraw.Draw(img1).rectangle([0, 0, 1079, 2399], outline=(255, 0, 128), width=1)
        p1 = tmp / "f1_p3.png"
        img1.save(p1, format="PNG", icc_profile=icc_p3)
        res1, pdf1 = run_pdf_fixture(adb, serial, p1, "f1_p3", scale=3.0, title="PhoneP3", out_dir=tmp)
        assert res1["ok"] and pdf1 is not None
        verify_exact_pdf(pdf1, img1, icc_p3, exp_w_pt=360.0, exp_h_pt=800.0)
        print("Fixture 1+5 (1080x2400 + Display P3 ICC) PASS: 0 pixel diffs, 360x800pt, ICC=536B")
        run_negative_self_tests(pdf1, img1, icc_p3, tmp)

        # Fixture 2: Odd size 1001x777 @ 2.0x.
        img2 = Image.new("RGB", (1001, 777), (17, 134, 209))
        ImageDraw.Draw(img2).line([(0, 0), (1000, 776)], fill=(255, 212, 59), width=1)
        p2 = tmp / "f2_odd.png"
        img2.save(p2, format="PNG")
        res2, pdf2 = run_pdf_fixture(adb, serial, p2, "f2_odd", scale=2.0, title="OddSize", out_dir=tmp)
        assert res2["ok"] and pdf2 is not None
        verify_exact_pdf(pdf2, img2, None, exp_w_pt=500.5, exp_h_pt=388.5)
        print("Fixture 2 (1001x777 @ 2x) PASS: 0 pixel diffs, 500.5x388.5pt")

        # Fixture 3: 1080x5000 scrolling PNG @ 3.0x.
        img3 = Image.new("RGB", (1080, 5000), (245, 246, 248))
        ImageDraw.Draw(img3).rectangle([20, 20, 1060, 4980], outline=(21, 23, 26), width=2)
        p3 = tmp / "f3_scroll.png"
        img3.save(p3, format="PNG")
        res3, pdf3 = run_pdf_fixture(adb, serial, p3, "f3_scroll", scale=3.0, title="Scroll", out_dir=tmp)
        assert res3["ok"] and pdf3 is not None
        verify_exact_pdf(pdf3, img3, None, exp_w_pt=360.0, exp_h_pt=5000.0 / 3.0)
        print("Fixture 3 (1080x5000 scrolling) PASS: 0 pixel diffs, 360.0x1666.67pt")

        # Fixture 4: Ultra-tall 200x60000 PNG -> MediaBox clamped to 14,400 pt.
        img4 = Image.new("RGB", (200, 60000), (240, 240, 240))
        ImageDraw.Draw(img4).rectangle([0, 0, 199, 59999], outline=(10, 20, 30), width=1)
        p4 = tmp / "f4_ultratall.png"
        img4.save(p4, format="PNG")
        res4, pdf4 = run_pdf_fixture(adb, serial, p4, "f4_ultratall", scale=3.0, title="UltraTall", out_dir=tmp)
        assert res4["ok"] and pdf4 is not None
        exp_scale4 = 60000.0 / 14400.0
        verify_exact_pdf(pdf4, img4, None, exp_w_pt=200.0 / exp_scale4, exp_h_pt=14400.0)
        print("Fixture 4 (200x60000 ultra-tall clamp) PASS: 0 pixel diffs, MediaBox clamped to 14400pt")

        # Fixture 6: Opaque RGBA PNG.
        img6 = Image.new("RGBA", (320, 240), (40, 120, 200, 255))
        p6 = tmp / "f6_opaque_rgba.png"
        img6.save(p6, format="PNG")
        res6, pdf6 = run_pdf_fixture(adb, serial, p6, "f6_rgba", scale=2.0, title="OpaqueRGBA", out_dir=tmp)
        assert res6["ok"] and pdf6 is not None
        verify_exact_pdf(pdf6, img6.convert("RGB"), None, exp_w_pt=160.0, exp_h_pt=120.0)
        print("Fixture 6 (opaque RGBA) PASS: alpha dropped, 0 pixel diffs")

        # Fixture 7: Real transparency RGBA PNG must be refused cleanly.
        img7 = Image.new("RGBA", (200, 200), (40, 120, 200, 255))
        img7.putpixel((50, 50), (40, 120, 200, 120))
        p7 = tmp / "f7_trans.png"
        img7.save(p7, format="PNG")
        res7, pdf7 = run_pdf_fixture(adb, serial, p7, "f7_trans", scale=2.0, title="TransparentShot", out_dir=tmp)
        if res7.get("ok") or pdf7 is not None or "transparency" not in str(res7.get("error", "")).lower():
            raise RuntimeError(f"Expected transparency refusal, got {res7}")
        print(f"Fixture 7 (real transparency refused) PASS: error={res7['error']!r}")

        # Fixture 8a (Finding 3): Display P3 JPEG with EXIF orientation 6 (90 deg CW) + saturated P3 colours!
        img8_raw = Image.new("RGB", (400, 200), (60, 200, 60))
        ImageDraw.Draw(img8_raw).rectangle([0, 0, 199, 199], fill=(220, 40, 120))
        exif = img8_raw.getexif()
        exif[274] = 6  # Rotate 90 CW -> 200x400 upright
        p8 = tmp / "f8_p3_exif.jpg"
        img8_raw.save(p8, format="JPEG", quality=98, subsampling=0, exif=exif.tobytes(), icc_profile=icc_p3)
        ref8 = ImageOps.exif_transpose(Image.open(p8)).convert("RGB")
        res8, pdf8 = run_pdf_fixture(adb, serial, p8, "f8_p3_jpg", mime="image/jpeg", scale=2.0, title="JpegP3Exif", out_dir=tmp)
        assert res8["ok"] and pdf8 is not None
        if res8["width"] != 200 or res8["height"] != 400:
            raise RuntimeError(f"EXIF orientation 6 not applied: got {res8['width']}x{res8['height']}, exp 200x400")
        diff8 = verify_exact_pdf(pdf8, ref8, icc_p3, exp_w_pt=100.0, exp_h_pt=200.0, max_channel_diff=4)
        print(f"Fixture 8a (Display P3 JPEG + EXIF 90 CW) PASS: 200x400, ICC=536B, max_channel_diff={diff8}")

        # Fixture 8b (Finding 3): sRGB JPEG with sRGB ICC -> pixel comparison + sRGB ICC preserved.
        img8b = Image.new("RGB", (240, 180), (60, 200, 60))
        ImageDraw.Draw(img8b).rectangle([0, 0, 119, 179], fill=(220, 40, 120))
        p8b = tmp / "f8b_srgb.jpg"
        img8b.save(p8b, format="JPEG", quality=98, subsampling=0, icc_profile=icc_srgb)
        ref8b = Image.open(p8b).convert("RGB")
        res8b, pdf8b = run_pdf_fixture(adb, serial, p8b, "f8b_srgb_jpg", mime="image/jpeg", scale=2.0, title="JpegSrgb", out_dir=tmp)
        assert res8b["ok"] and pdf8b is not None
        diff8b = verify_exact_pdf(pdf8b, ref8b, icc_srgb, exp_w_pt=120.0, exp_h_pt=90.0, max_channel_diff=4)
        print(f"Fixture 8b (sRGB JPEG + sRGB ICC) PASS: 240x180, max_channel_diff={diff8b}")

        # Fixture 8c (Finding 3): CMYK JPEG with CMYK ICC -> converted to sRGB, CMYK ICC DROPPED (/DeviceRGB).
        img8c_rgb = Image.new("RGB", (200, 200), (60, 140, 210))
        img8c_cmyk = ImageCms.profileToProfile(
            img8c_rgb,
            ImageCms.createProfile("sRGB"),
            ImageCms.ImageCmsProfile(io.BytesIO(icc_cmyk)),
            outputMode="CMYK",
        )
        p8c = tmp / "f8c_cmyk.jpg"
        img8c_cmyk.save(p8c, format="JPEG", quality=96, icc_profile=icc_cmyk)
        res8c, pdf8c = run_pdf_fixture(adb, serial, p8c, "f8c_cmyk_jpg", mime="image/jpeg", scale=2.0, title="JpegCmyk", out_dir=tmp)
        assert res8c["ok"] and pdf8c is not None
        # Verify valid PDF, /DeviceRGB (CMYK ICC dropped), and non-corrupted RGB colors.
        verify_exact_pdf(pdf8c, None, None, exp_w_pt=100.0, exp_h_pt=100.0, expect_device_rgb=True)
        with pikepdf.open(pdf8c) as pdf:
            cmyk_px = bytes(pdf.pages[0].Resources.XObject["/Im0"].read_bytes())
        # Center pixel should be roughly bluish (B > R), not inverted CMYK garbage.
        mid = (100 * 200 + 100) * 3
        mr, mg, mb_v = cmyk_px[mid], cmyk_px[mid + 1], cmyk_px[mid + 2]
        if not (mb_v > mr + 40):
            raise RuntimeError(f"CMYK JPEG decoded RGB looks wrong: center=({mr},{mg},{mb_v})")
        print(f"Fixture 8c (CMYK JPEG) PASS: /DeviceRGB (CMYK ICC dropped), center RGB=({mr},{mg},{mb_v})")

        # Fixture 8d (Finding 3): Display P3 lossless WebP -> 0 pixel diffs + exact 536B Display P3 ICC!
        img8d = Image.new("RGB", (220, 220), (60, 200, 60))
        ImageDraw.Draw(img8d).rectangle([0, 0, 109, 219], fill=(220, 40, 120))
        p8d = tmp / "f8d_p3.webp"
        img8d.save(p8d, format="WEBP", lossless=True, icc_profile=icc_p3)
        res8d, pdf8d = run_pdf_fixture(adb, serial, p8d, "f8d_p3_webp", mime="image/webp", scale=2.0, title="WebpP3", out_dir=tmp)
        assert res8d["ok"] and pdf8d is not None
        verify_exact_pdf(pdf8d, img8d, icc_p3, exp_w_pt=110.0, exp_h_pt=110.0, max_channel_diff=0)
        print("Fixture 8d (Display P3 lossless WebP) PASS: 0 pixel diffs, ICC=536B")

        # Fixture 8e (Recheck Finding 4): JPEG with P3 primaries + unusual table curv LUT -> ICC dropped (/DeviceRGB)!
        weird_icc = build_p3_unusual_table_icc()
        img8e = Image.new("RGB", (200, 200), (140, 140, 140))
        ImageDraw.Draw(img8e).rectangle([20, 20, 179, 179], fill=(180, 90, 50))
        p8e = tmp / "f8e_weird_trc.jpg"
        img8e.save(p8e, format="JPEG", quality=96, subsampling=0, icc_profile=weird_icc)
        res8e, pdf8e = run_pdf_fixture(adb, serial, p8e, "f8e_weird_trc", mime="image/jpeg", scale=2.0, title="JpegWeirdTrc", out_dir=tmp)
        assert res8e["ok"] and pdf8e is not None
        verify_exact_pdf(pdf8e, None, None, exp_w_pt=100.0, exp_h_pt=100.0, expect_device_rgb=True)
        print("Fixture 8e (P3 primaries + unusual table curve JPEG) PASS: curve mismatch caught, /DeviceRGB")

        # Fixture 8f (Recheck Finding 8): 1440 x 20000 tall JPEG decoded in row blocks without OOM!
        img8f = Image.new("RGB", (1440, 20000), (242, 244, 248))
        d8f = ImageDraw.Draw(img8f)
        d8f.rectangle([0, 0, 1439, 999], fill=(40, 120, 200))
        d8f.rectangle([0, 19000, 1439, 19999], fill=(200, 80, 60))
        p8f = tmp / "f8f_tall_1440x20000.jpg"
        img8f.save(p8f, format="JPEG", quality=92)
        res8f, pdf8f = run_pdf_fixture(
            adb, serial, p8f, "f8f_tall_jpg", mime="image/jpeg", scale=3.0, title="TallJpeg", out_dir=tmp, timeout_s=120.0
        )
        assert res8f["ok"] and pdf8f is not None
        if res8f["width"] != 1440 or res8f["height"] != 20000:
            raise RuntimeError(f"1440x20000 JPEG dims mismatch: {res8f}")
        verify_exact_pdf(pdf8f, None, None, exp_w_pt=1440.0 / 3.0, exp_h_pt=20000.0 / 3.0)
        with pikepdf.open(pdf8f) as pdf:
            im8f = pdf.pages[0].Resources.XObject["/Im0"]
            if int(im8f.Width) != 1440 or int(im8f.Height) != 20000:
                raise RuntimeError(f"/Im0 dims mismatch: {im8f.Width}x{im8f.Height}")
            raw8f = bytes(im8f.read_bytes())
            # Top band (blue) and bottom band (red) must match!
            top_px = (raw8f[500 * 1440 * 3 + 720 * 3], raw8f[500 * 1440 * 3 + 720 * 3 + 1], raw8f[500 * 1440 * 3 + 720 * 3 + 2])
            bot_px = (raw8f[19500 * 1440 * 3 + 720 * 3], raw8f[19500 * 1440 * 3 + 720 * 3 + 1], raw8f[19500 * 1440 * 3 + 720 * 3 + 2])
            if abs(top_px[0] - 40) > 10 or abs(top_px[2] - 200) > 10 or abs(bot_px[0] - 200) > 10:
                raise RuntimeError(f"1440x20000 tall JPEG pixels wrong: top={top_px}, bot={bot_px}")
        print(f"Fixture 8f (1440x20000 tall JPEG row-block decode) PASS: 0 OOM, top={top_px}, bot={bot_px}")

        # Naming table check via DebugTestActivity.
        nfd_tr = unicodedata.normalize("NFD", "İstanbul çağrı")
        nfc_tr = unicodedata.normalize("NFC", "İstanbul çağrı")
        naming_cases = [
            {"raw": "a/b:c\\d*e?f", "expected_san": "a-b-c-d-e-f"},
            {"raw": nfd_tr, "expected_san": nfc_tr},
            {"raw": "...leading.dots...", "expected_san": "leading.dots"},
            {"raw": "   ", "fallback": "Area", "expected_san": "Area"},
            {"raw": "CON", "expected_san": "CON_"},
            {"raw": "NUL.pdf", "expected_san": "NUL_.pdf"},
            {"raw": "a" * 300, "expected_san": "a" * 120},
            {"raw": "🐼" * 300, "expected_san": "🐼" * 50},
        ]
        cases_local = tmp / "naming_cases.json"
        cases_local.write_text(json.dumps(naming_cases, ensure_ascii=False), encoding="utf-8")
        push_debug_file(adb, serial, cases_local, "naming_cases.json")
        clear_debug_result(adb, serial, "naming")
        adb_cmd(
            adb,
            serial,
            "shell",
            "am",
            "start",
            "-n",
            f"{PACKAGE_NAME}/.DebugTestActivity",
            "--es",
            "mode",
            "naming",
            "--es",
            "run_id",
            "naming",
            "--es",
            "cases_path",
            "naming_cases.json",
        )
        nres = wait_for_debug_result(adb, serial, "naming", tmp)
        assert nres["ok"]
        for inp, got in zip(naming_cases, nres["results"]):
            if got["sanitized"] != inp["expected_san"]:
                raise RuntimeError(f"Naming mismatch for {inp['raw']!r}: got {got['sanitized']!r}, exp {inp['expected_san']!r}")
            if got["utf8_bytes"] > 255:
                raise RuntimeError(f"Filename exceeds 255 UTF-8 bytes: {got}")
        print(f"Naming table PASS: all {len(naming_cases)} cases exact and <= 255 UTF-8 bytes")

        # Duplicate non-overwrite check: save 3 PDFs with identical title & timestamp.
        c1_res, c1_pdf = run_pdf_fixture(adb, serial, p6, "dup1", scale=2.0, title="SameTitle", timestamp="2026-12-31 19.00", out_dir=tmp)
        assert c1_res["ok"] and c1_pdf is not None
        h1_before = hashlib.sha256(c1_pdf.read_bytes()).hexdigest()
        c2_res, _ = run_pdf_fixture(adb, serial, p2, "dup2", scale=2.0, title="SameTitle", timestamp="2026-12-31 19.00", out_dir=tmp)
        c3_res, _ = run_pdf_fixture(adb, serial, p2, "dup3", scale=2.0, title="SameTitle", timestamp="2026-12-31 19.00", out_dir=tmp)
        names = [c1_res["display_name"], c2_res["display_name"], c3_res["display_name"]]
        exp_names = [
            "SameTitle 2026-12-31 19.00.pdf",
            "SameTitle 2026-12-31 19.00 2.pdf",
            "SameTitle 2026-12-31 19.00 3.pdf",
        ]
        if names != exp_names:
            raise RuntimeError(f"Collision naming mismatch: got {names}, exp {exp_names}")
        c1_again = tmp / "dup1_recheck.pdf"
        adb_cmd(adb, serial, "pull", f"{get_pandashot_dir(adb, serial)}/{exp_names[0]}", str(c1_again))
        h1_after = hashlib.sha256(c1_again.read_bytes()).hexdigest()
        if h1_before != h1_after:
            raise RuntimeError("First file hash changed after saving duplicate names!")
        print(f"No-overwrite collision PASS: {names}, first file SHA-256 unchanged")

    print("PASS: AT02 passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
