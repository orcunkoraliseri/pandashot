"""WT09: Chrome Ctrl+P full web page saving on Windows (sharp real-text PDF, no picture fallback, direct tests)."""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import pikepdf
from PIL import Image
import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402


def _assert_not_picture_fallback(pdf_path: Path) -> None:
    """Verify the saved PDF is Chrome's real-text vector PDF, NOT PandaShot's full-page raster fallback."""
    with pikepdf.open(pdf_path) as pdf:
        probs = pdf.check()
        if probs:
            raise RuntimeError(f"{pdf_path.name} syntax problems: {probs}")
        if len(pdf.pages) != 1:
            raise RuntimeError(f"{pdf_path.name} expected 1 page, got {len(pdf.pages)}")
        page = pdf.pages[0]
        res = page.get("/Resources", {})
        xobjs = res.get("/XObject", {}) if res else {}
        fonts = res.get("/Font", {}) if res else {}

        # Picture fallback writes a single full-page raster /Im0 and ONLY /PandaShotInvisible fonts.
        has_im0 = "/Im0" in xobjs
        font_names: list[str] = []
        for _k, fobj in (fonts.items() if fonts else []):
            bf = str(fobj.get("/BaseFont", ""))
            font_names.append(bf)
        only_invisible = bool(font_names) and all("PandaShotInvisible" in fn for fn in font_names)
        if has_im0 and only_invisible:
            raise RuntimeError(
                f"{pdf_path.name} is a picture fallback (/Im0 + only PandaShotInvisible), not Chrome's sharp real-text PDF!"
            )
        if not font_names:
            raise RuntimeError(f"{pdf_path.name} has no PDF fonts!")


def _build_paragraph_pdf_and_view(tmp: Path) -> tuple[bytes, bytes, list[list[object]]]:
    """Create a 500x160 white PDF with a long multi-word TJ line and matching PNG view."""
    stream = (
        b"1 1 1 rg 0 0 500 160 re f\n"
        b"0 0 0 rg BT /F1 12 Tf 1 0 0 1 20 120 Tm "
        b"[(AlphaWord ) -10 (BravoWord ) (CharlieWord ) (DeltaWord ) (EchoWord ) (FoxtrotWord)] TJ ET\n"
    )
    widths = "500 ".repeat(96) if hasattr("500 ", "repeat") else ("500 " * 96)
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 500 160] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream\nendobj\n",
        f"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /FirstChar 32 /LastChar 127 /Widths [ {widths} ] >>\nendobj\n".encode(),
    ]
    pdf = b"%PDF-1.4\n"
    offs: list[int] = []
    for o in objs:
        offs.append(len(pdf))
        pdf += o
    xref = len(pdf)
    pdf += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
    for off in offs:
        pdf += f"{off:010d} 00000 n \n".encode()
    pdf += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()

    # Render the exact view using pdfium so pixels match the vector text.
    doc = pdfium.PdfDocument(pdf)
    try:
        pil_img = doc[0].render(scale=1.0).to_pil().convert("RGB")
    finally:
        doc.close()
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    # At 6 pt/char, baseline y_from_top = 160 - 120 = 40 -> box y=28, h=12.
    words: list[list[object]] = [
        ["AlphaWord", 20.0, 28.0, 54.0, 12.0],
        ["BravoWord", 80.0, 28.0, 54.0, 12.0],
        ["CharlieWord", 140.0, 28.0, 66.0, 12.0],
        ["DeltaWord", 212.0, 28.0, 54.0, 12.0],
        ["EchoWord", 272.0, 28.0, 48.0, 12.0],
        ["FoxtrotWord", 326.0, 28.0, 66.0, 12.0],
    ]
    return pdf, buf.getvalue(), words


def _send_native(exe: Path, cfg: Path, pdf_bytes: bytes, view_png: bytes, words: list[list[object]]) -> dict:
    env = os.environ.copy()
    env["PANDASHOT_PAGE_CONFIG_DIR"] = str(cfg)
    p = subprocess.Popen(
        [str(exe), "chrome-extension://amkejpppjkfgjpabhjfagbbkedakmofo/"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert p.stdin and p.stdout

    def send(obj: dict) -> dict:
        b = json.dumps(obj).encode("utf-8")
        p.stdin.write(struct.pack("<I", len(b)) + b)
        p.stdin.flush()
        raw_len = p.stdout.read(4)
        if not raw_len:
            err = p.stderr.read().decode("utf-8", errors="replace") if p.stderr else ""
            raise RuntimeError(f"Native host closed unexpectedly: {err}")
        n = struct.unpack("<I", raw_len)[0]
        return json.loads(p.stdout.read(n).decode("utf-8"))

    try:
        send({"type": "hello"})
        send({"type": "start", "title": "DirectParagraph", "width": 500})
        send({"type": "view", "data": base64.b64encode(view_png).decode("ascii")})
        send({"type": "text-part", "data": base64.b64encode(pdf_bytes).decode("ascii")})
        return send(
            {
                "type": "text-pdf",
                "crop": [0.0, 0.0, 500.0, 160.0],
                "words": words,
                "text": words,
            }
        )
    finally:
        p.stdin.close()
        p.wait(timeout=15)


def main() -> int:
    print("=== WT09: Chrome Ctrl+P full web page saving on Windows ===")
    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Executable not found: {exe}")

    with tempfile.TemporaryDirectory(prefix="pandashot_wt09_", ignore_cleanup_errors=True) as tmp_name:
        work = Path(tmp_name)

        # 1. Direct native-messaging check: long multi-word line MUST return 'path', while wrong view & shifted words MUST be refused.
        pdf_bytes, view_png, words = _build_paragraph_pdf_and_view(work)
        dcfg = work / "direct_cfg"
        dcfg.mkdir()
        (dcfg / "settings.json").write_text(
            json.dumps({"output_folder": str(work / "direct_out")}), encoding="utf-8"
        )
        ans_ok = _send_native(exe, dcfg, pdf_bytes, view_png, words)
        if "path" not in ans_ok:
            raise RuntimeError(f"Direct long-paragraph text-pdf was refused: {ans_ok}")
        print(f"  Direct long-paragraph text-pdf PASS: {ans_ok['path']}")

        # Negative 1: completely wrong color view MUST be refused.
        dark_buf = io.BytesIO()
        Image.new("RGB", (500, 160), (0, 0, 0)).save(dark_buf, format="PNG")
        ans_bad_img = _send_native(exe, dcfg, pdf_bytes, dark_buf.getvalue(), words)
        if "refused" not in ans_bad_img:
            raise RuntimeError(f"Mismatched view was unexpectedly accepted: {ans_bad_img}")

        # Negative 2: words at completely wrong coordinates MUST NOT match initial PDF text.
        shifted_words = [["FoxtrotWord", 20.0, 28.0, 66.0, 12.0], ["AlphaWord", 350.0, 28.0, 54.0, 12.0]]
        # Pass empty `text` so rescue layer cannot inject fake words, proving shifted words are refused.
        env = os.environ.copy()
        env["PANDASHOT_PAGE_CONFIG_DIR"] = str(dcfg)
        p = subprocess.Popen(
            [str(exe), "chrome-extension://amkejpppjkfgjpabhjfagbbkedakmofo/"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        assert p.stdin and p.stdout
        for msg in (
            {"type": "hello"},
            {"type": "start", "title": "Shifted", "width": 500},
            {"type": "view", "data": base64.b64encode(view_png).decode("ascii")},
            {"type": "text-part", "data": base64.b64encode(pdf_bytes).decode("ascii")},
            {"type": "text-pdf", "crop": [0.0, 0.0, 500.0, 160.0], "words": shifted_words, "text": []},
        ):
            b = json.dumps(msg).encode("utf-8")
            p.stdin.write(struct.pack("<I", len(b)) + b)
            p.stdin.flush()
            n = struct.unpack("<I", p.stdout.read(4))[0]
            last_ans = json.loads(p.stdout.read(n).decode("utf-8"))
        p.stdin.close()
        p.wait(timeout=15)
        if "refused" not in last_ans:
            raise RuntimeError(f"Shifted words were unexpectedly accepted: {last_ans}")
        print(f"  Direct negative checks PASS (bad_view={ans_bad_img['refused']!r}, shifted={last_ans['refused']!r}).")

        # 2. Full real Chrome Ctrl+P run on long.html and inner.html — MUST use real text PDF (zero fallback!).
        proc = subprocess.run(
            [
                "node",
                str(wc.REPO_ROOT / "checks" / "webpage" / "run.mjs"),
                str(exe),
                str(work),
                "long.html",
                "inner.html",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        print(proc.stdout.strip())
        if proc.stderr.strip():
            print(proc.stderr.strip())
        if proc.returncode != 0:
            raise RuntimeError(f"checks/webpage/run.mjs failed with rc={proc.returncode}")

        summaries: list[dict] = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    summaries.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        if len(summaries) != 2:
            raise RuntimeError(f"Expected 2 JSON page summaries from run.mjs, got {summaries}")
        for item in summaries:
            if item.get("fallback"):
                raise RuntimeError(
                    f"Chrome page {item.get('page')} fell back to picture mode! refused={item.get('refused')!r}"
                )

        out_dir = work / "out"
        pdfs = sorted(out_dir.glob("*.pdf"))
        if len(pdfs) != 2:
            raise RuntimeError(f"Expected 2 saved web PDFs, found {len(pdfs)}: {pdfs}")

        for pdf_path in pdfs:
            _assert_not_picture_fallback(pdf_path)
            doc = pdfium.PdfDocument(str(pdf_path))
            try:
                text = doc[0].get_textpage().get_text_range().strip()
            finally:
                doc.close()
            if len(text) < 20:
                raise RuntimeError(f"{pdf_path.name} has too little searchable text ({len(text)} chars)")
            print(
                f"  Verified sharp real-text web PDF {pdf_path.name}: 1 page, valid syntax, "
                f"{pdf_path.stat().st_size} bytes, {len(text)} searchable chars"
            )

    print("PASS: WT09 Chrome Ctrl+P Windows checks passed (real text PDFs, zero fallback).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
