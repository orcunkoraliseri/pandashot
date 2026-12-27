"""T08 verification: DMG, installed app audit, T02-T07b, Rosetta, offline, hygiene."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pikepdf
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t02_pdf  # noqa: E402
import t03a_ocr  # noqa: E402
import t04_screenshot as t04  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DMG_PATH = REPO_ROOT / "dist-release" / "PandaShot.dmg"
INSTALLED_APP = Path("/Applications/PandaShot.app")
EXPECTED_IMAGE_ALLOWLIST = {"32x32.png", "128x128.png", "icon.icns"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".icns", ".gif", ".webp", ".tiff", ".bmp"}
SANDBOX_PROFILE = "(version 1) (allow default) (deny network*)"


def audit_bundle_cleanliness(app_path: Path, check_repo: bool = True) -> tuple[bool, str]:
    """Verify no PDFs in app/root/git, no samples-private/, only expected images."""
    bad_pdfs = [str(p) for p in app_path.rglob("*.pdf")]
    if bad_pdfs:
        return False, f"Unexpected PDF(s) inside app bundle: {bad_pdfs}"

    unexpected_images: list[str] = []
    for item in app_path.rglob("*"):
        if item.is_file() and item.suffix.lower() in IMAGE_EXTS:
            if item.name not in EXPECTED_IMAGE_ALLOWLIST:
                unexpected_images.append(str(item.relative_to(app_path)))
    if unexpected_images:
        return False, f"Unexpected image(s) inside app bundle: {unexpected_images}"

    if check_repo:
        tracked_pdfs = subprocess.check_output(
            ["git", "ls-files", "*.pdf"], cwd=REPO_ROOT, text=True
        ).strip()
        if tracked_pdfs:
            return False, f"Git tracks PDF file(s): {tracked_pdfs}"
        root_pdfs = [p.name for p in REPO_ROOT.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
        if root_pdfs:
            return False, f"PDF file(s) in project root: {root_pdfs}"
        if (REPO_ROOT / "samples-private").exists():
            return False, "samples-private/ unexpectedly exists"
    return True, "0 PDFs, no samples-private/, all app images on allowlist"


def run_rosetta_t02_checks(app_path: Path) -> None:
    """Run T02 --image exactness checks through Rosetta (arch -x86_64)."""
    bin_path = app_path / "Contents" / "MacOS" / "pandashot"
    fixtures = t02_pdf.create_fixtures()
    with tempfile.TemporaryDirectory(prefix="pandashot_t08_rosetta_") as tmp_name:
        out_root = Path(tmp_name)
        for name, (png_path, scale, exp_icc, expect_ok) in fixtures.items():
            case_dir = out_root / name
            case_dir.mkdir(parents=True)
            proc = subprocess.run(
                [
                    "/usr/bin/arch",
                    "-x86_64",
                    str(bin_path),
                    "--image",
                    str(png_path),
                    "--scale",
                    str(scale),
                    "--out",
                    str(case_dir),
                    "--title",
                    name,
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            pdfs = list(case_dir.glob("*.pdf"))
            if not expect_ok:
                if proc.returncode == 0 or pdfs:
                    raise RuntimeError(f"Rosetta T02 [{name}] should have been refused.")
                continue
            if proc.returncode != 0 or len(pdfs) != 1:
                raise RuntimeError(f"Rosetta T02 [{name}] failed: rc={proc.returncode} {proc.stderr}")
            with Image.open(png_path) as im:
                src_rgb = im.convert("RGB")
            ok, msg = t02_pdf.verify_pdf_exact(pdfs[0], src_rgb, exp_icc, scale)
            if not ok:
                raise RuntimeError(f"Rosetta T02 [{name}] invalid: {msg}")
    print("Rosetta T02 --image checks PASS (Real Intel hardware: NOT TESTED).")


def run_offline_sandbox_checks(app_path: Path) -> None:
    """Verify Screen Shot & Area Shot work with all network blocked via sandbox-exec."""
    # Negative self-test: confirm the exact sandbox profile blocks outbound network.
    neg = subprocess.run(
        [
            "/usr/bin/sandbox-exec",
            "-p",
            SANDBOX_PROFILE,
            sys.executable,
            "-c",
            "import socket; s = socket.socket(); s.settimeout(1); s.connect(('1.1.1.1', 80))",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if neg.returncode == 0:
        raise RuntimeError("Offline negative test failed: sandbox allowed network!")
    print("Sandbox negative self-test PASS: outbound socket blocked.")

    bin_path = app_path / "Contents" / "MacOS" / "pandashot"
    with tempfile.TemporaryDirectory(prefix="pandashot_t08_offline_") as tmp_name:
        tmp = Path(tmp_name)
        cfg_dir = tmp / "cfg"
        for mode, extra in (
            ("screen", []),
            ("area", ["--rect", "100,100,240,180"]),
        ):
            out_dir = tmp / mode
            st_file = tmp / f"{mode}.json"
            proc = subprocess.run(
                [
                    "/usr/bin/sandbox-exec",
                    "-p",
                    SANDBOX_PROFILE,
                    str(bin_path),
                    "--shot",
                    mode,
                    *extra,
                    "--out",
                    str(out_dir),
                    "--config-dir",
                    str(cfg_dir),
                    "--status-file",
                    str(st_file),
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=45,
            )
            if proc.returncode != 0 or not st_file.is_file():
                raise RuntimeError(
                    f"Offline {mode} Shot failed: rc={proc.returncode}, stderr={proc.stderr}"
                )
            st = json.loads(st_file.read_text(encoding="utf-8"))
            if not st.get("ok"):
                raise RuntimeError(f"Offline {mode} Shot status not ok: {st}")
            t04.audit_stop_timeout(st, f"offline_{mode}")
            with pikepdf.open(st["pdf_path"]) as pdf:
                if pdf.check() or len(pdf.pages) != 1:
                    raise RuntimeError(f"Offline {mode} PDF invalid!")
            print(f"Offline sandbox {mode} Shot PASS: {Path(st['pdf_path']).name}")


def audit_no_network_clients() -> None:
    """Confirm app code and direct dependencies use no network client."""
    cargo_toml = (REPO_ROOT / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
    banned_clients = ("reqwest", "ureq", "hyper", "surf", "isahc", "curl", "attohttpc")
    for name in banned_clients:
        if name in cargo_toml:
            raise RuntimeError(f"Network client crate '{name}' found in Cargo.toml!")

    pkg_json = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    deps = {**pkg_json.get("dependencies", {}), **pkg_json.get("devDependencies", {})}
    for bad in ("axios", "node-fetch", "undici", "got", "superagent"):
        if bad in deps:
            raise RuntimeError(f"Network client package '{bad}' found in package.json!")

    patterns = ("fetch(", "XMLHttpRequest", "WebSocket", "TcpStream", "UdpSocket", "reqwest::", "ureq::")
    hits: list[str] = []
    for root in (REPO_ROOT / "src", REPO_ROOT / "src-tauri" / "src"):
        for item in root.rglob("*"):
            if item.is_file() and item.suffix in (".rs", ".js", ".ts", ".m", ".swift"):
                text = item.read_text(encoding="utf-8", errors="ignore")
                for lineno, line in enumerate(text.splitlines(), 1):
                    for pat in patterns:
                        if pat in line:
                            hits.append(f"{item}:{lineno}: {line.strip()}")
    if hits:
        raise RuntimeError("Network call pattern found in app code:\n" + "\n".join(hits))
    print(f"Dependency & source network audit PASS (js_deps={list(deps.keys())}).")


def main() -> int:
    """Run all T08 release checks against the DMG and /Applications/PandaShot.app."""
    print("=== T08: Release DMG, installed app, and full audit ===")
    if not DMG_PATH.is_file():
        raise RuntimeError(f"DMG missing: {DMG_PATH}")
    if not INSTALLED_APP.is_dir():
        raise RuntimeError(f"Installed app missing: {INSTALLED_APP}")

    # 1. Mount DMG and confirm contents.
    with tempfile.TemporaryDirectory(prefix="pandashot_t08_mnt_") as mnt_name:
        subprocess.run(
            ["/usr/bin/hdiutil", "attach", str(DMG_PATH), "-mountpoint", mnt_name, "-nobrowse", "-readonly", "-quiet"],
            check=True,
        )
        try:
            mnt = Path(mnt_name)
            if not (mnt / "PandaShot.app").is_dir() or not (mnt / "Applications").is_symlink():
                raise RuntimeError("DMG missing PandaShot.app or Applications symlink.")
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", mnt_name, "-quiet"], check=False)
    print(f"DMG structure PASS: {DMG_PATH}")

    # 2. Code signature + universal Mach-O + minos 13.0 + clean dylibs.
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(INSTALLED_APP)], check=True)
    req = subprocess.check_output(
        ["/usr/bin/codesign", "-d", "-r-", str(INSTALLED_APP)],
        text=True,
        stderr=subprocess.STDOUT,
    )
    if "cdhash" in req.lower() or 'identifier "org.pandashot.desktop"' not in req:
        raise RuntimeError(f"Unexpected signature on installed app: {req.strip()}")
    t03a_ocr.check_macho_bundle(INSTALLED_APP)

    # 3. Cleanliness audit + negative self-test with invented PDF in temp copy.
    ok_clean, clean_msg = audit_bundle_cleanliness(INSTALLED_APP, check_repo=True)
    if not ok_clean:
        raise RuntimeError(f"Cleanliness audit failed: {clean_msg}")
    with tempfile.TemporaryDirectory(prefix="pandashot_t08_negpdf_") as tmp_name:
        tmp_app = Path(tmp_name) / "PandaShot.app"
        shutil.copytree(INSTALLED_APP, tmp_app, symlinks=True)
        (tmp_app / "Contents" / "Resources" / "invented_bad.pdf").write_bytes(b"%PDF-1.7\n")
        ok_neg, _ = audit_bundle_cleanliness(tmp_app, check_repo=False)
        if ok_neg:
            raise RuntimeError("Negative cleanliness test accepted invented PDF!")
    print(f"Cleanliness audit + negative self-test PASS: {clean_msg}")

    # 4. Run T02 through T07b against /Applications/PandaShot.app.
    env = os.environ.copy()
    env["PANDASHOT_APP"] = str(INSTALLED_APP)
    for ticket in ("T02", "T03a", "T03b", "T04", "T05", "T06a", "T06b", "T07a", "T07b"):
        print(f"--- T08 running {ticket} against {INSTALLED_APP} ---")
        subprocess.run([str(REPO_ROOT / "checks" / "run.sh"), ticket], env=env, check=True)

    # 5. Rosetta T02 --image checks.
    run_rosetta_t02_checks(INSTALLED_APP)

    # 6. Offline sandbox Screen Shot & Area Shot + package/source network audit.
    run_offline_sandbox_checks(INSTALLED_APP)
    audit_no_network_clients()

    # 7. Earlier OWNER steps listed with dates, never falsely marked passed.
    print("Owner steps summary:")
    print("  T00(c) full-screen panel: CONFIRMED by owner on 2026-12-26")
    print("  T01, T04, T05, T06a, T06b, T07a, T07b, T08: pending (see docs/plan/owner-checklist.md)")
    print("  Second monitor: NOT TESTED | Real Intel hardware: NOT TESTED")
    print("PASS: T08 release checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
