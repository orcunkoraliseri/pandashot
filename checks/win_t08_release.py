"""WT08: Windows NSIS installer, portable zip, licences, Chrome registry cleanup, cleanliness & no-network audit, and packaged app checks."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import winreg
import zipfile

from PIL import Image, ImageDraw
import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402

DIST_DIR = wc.REPO_ROOT / "dist-release"
INSTALLER_EXE = DIST_DIR / "PandaShot-Setup.exe"
PORTABLE_ZIP = DIST_DIR / "PandaShot-Windows-Portable.zip"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".icns", ".ico", ".gif", ".webp", ".tiff", ".bmp"}
ALLOWED_IMAGES = {
    "32x32.png",
    "128x128.png",
    "icon.ico",
    "icon.icns",
    "tray-idle.png",
    "tray-busy.png",
    "tray-win-idle.png",
    "tray-win-busy.png",
}
UNINST_ROOT = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
CHROME_NMH_KEY = r"Software\Google\Chrome\NativeMessagingHosts\org.pandashot.desktop"


def _reg_read_default(subkey: str) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, "")
            return str(val)
    except OSError:
        return None


def _reg_set_default(subkey: str, value: str) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, value)


def _reg_delete_key(subkey: str) -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
    except OSError:
        pass


def assert_no_existing_install() -> None:
    """Refuse to run silent NSIS install/uninstall if PandaShot is already installed for this user."""
    default_exe = wc.LOCAL_APPDATA / "PandaShot" / "pandashot.exe"
    if default_exe.is_file():
        raise RuntimeError(
            f"Refusing to run WT08 silent NSIS test because PandaShot is already installed at {default_exe}. "
            "Uninstall your existing PandaShot first so WT08 does not disturb it."
        )
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINST_ROOT, 0, winreg.KEY_READ) as root:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if "pandashot" in sub_name.lower() or "org.pandashot.desktop" in sub_name.lower():
                    raise RuntimeError(
                        f"Refusing to run WT08 silent NSIS test: existing install registry key HKCU\\{UNINST_ROOT}\\{sub_name} found."
                    )
                try:
                    with winreg.OpenKey(root, sub_name, 0, winreg.KEY_READ) as sk:
                        disp, _ = winreg.QueryValueEx(sk, "DisplayName")
                        if str(disp).strip().lower() == "pandashot":
                            raise RuntimeError(
                                f"Refusing to run WT08 silent NSIS test: existing install DisplayName='PandaShot' under {sub_name}."
                            )
                except OSError:
                    pass
    except OSError:
        pass


def verify_license_files(root_dir: Path, label: str) -> None:
    lic = root_dir / "LICENSE"
    tp = root_dir / "THIRD_PARTY.md"
    if not lic.is_file() or lic.stat().st_size < 1000:
        raise RuntimeError(f"{label} missing or truncated LICENSE: {lic}")
    if "GNU GENERAL PUBLIC LICENSE" not in lic.read_text(encoding="utf-8", errors="ignore"):
        raise RuntimeError(f"{label} LICENSE does not contain GPL-3.0 text")
    if not tp.is_file() or tp.stat().st_size < 1000:
        raise RuntimeError(f"{label} missing or truncated THIRD_PARTY.md: {tp}")
    tp_text = tp.read_text(encoding="utf-8")
    for required_notice in (
        "base64",
        "WebView2Loader.dll",
        "GCC Runtime Library Exception",
        "MinGW-w64",
        "Apache License, Version 2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "MIT License",
    ):
        if required_notice not in tp_text:
            raise RuntimeError(f"{label} THIRD_PARTY.md missing required notice: {required_notice!r}")


def audit_cleanliness(bundle_dir: Path, check_repo: bool = True) -> tuple[bool, str]:
    bad_pdfs = [str(p) for p in bundle_dir.rglob("*.pdf")]
    if bad_pdfs:
        return False, f"Unexpected PDF(s) inside bundle: {bad_pdfs}"
    bad_imgs = [
        str(p.relative_to(bundle_dir))
        for p in bundle_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and p.name not in ALLOWED_IMAGES
    ]
    if bad_imgs:
        return False, f"Unexpected image(s) inside bundle: {bad_imgs}"

    if check_repo:
        tracked = subprocess.check_output(
            ["git", "ls-files", "*.pdf"], cwd=wc.REPO_ROOT, text=True
        ).strip()
        if tracked:
            return False, f"Git tracks PDF file(s): {tracked}"
        root_pdfs = [p.name for p in wc.REPO_ROOT.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
        if root_pdfs:
            return False, f"PDF file(s) in project root: {root_pdfs}"
        if (wc.REPO_ROOT / "samples-private").exists():
            return False, "samples-private/ exists"
    return True, "0 PDFs, no samples-private/, clean image allowlist"


def audit_no_network_clients() -> None:
    cargo_toml = (wc.REPO_ROOT / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
    for bad in ("reqwest", "ureq", "hyper", "surf", "isahc", "curl", "attohttpc"):
        if bad in cargo_toml:
            raise RuntimeError(f"Network client crate '{bad}' found in Cargo.toml!")

    pkg_json = json.loads((wc.REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    deps = {**pkg_json.get("dependencies", {}), **pkg_json.get("devDependencies", {})}
    for bad in ("axios", "node-fetch", "undici", "got", "superagent"):
        if bad in deps:
            raise RuntimeError(f"Network package '{bad}' found in package.json!")

    patterns = ("fetch(", "XMLHttpRequest", "WebSocket", "TcpStream", "UdpSocket", "reqwest::", "ureq::")
    hits: list[str] = []
    for root in (wc.REPO_ROOT / "src", wc.REPO_ROOT / "src-tauri" / "src"):
        for item in root.rglob("*"):
            if item.is_file() and item.suffix in (".rs", ".js", ".ts", ".m", ".swift"):
                text = item.read_text(encoding="utf-8", errors="ignore")
                for lineno, line in enumerate(text.splitlines(), 1):
                    for pat in patterns:
                        if pat in line:
                            hits.append(f"{item}:{lineno}: {line.strip()}")
    if hits:
        raise RuntimeError("Network call pattern found in app code:\n" + "\n".join(hits))
    print(f"No-network audit PASS (js_deps={list(deps.keys())}).")


def main() -> int:
    print("=== WT08: Windows installer, portable zip, licences, and release audit ===")
    if not INSTALLER_EXE.is_file():
        raise RuntimeError(f"NSIS installer missing: {INSTALLER_EXE}")
    if not PORTABLE_ZIP.is_file():
        raise RuntimeError(f"Portable zip missing: {PORTABLE_ZIP}")

    assert_no_existing_install()
    prev_chrome_reg = _reg_read_default(CHROME_NMH_KEY)

    print(
        f"Artifacts found: {INSTALLER_EXE.name} ({INSTALLER_EXE.stat().st_size // 1024} KB), "
        f"{PORTABLE_ZIP.name} ({PORTABLE_ZIP.stat().st_size // 1024} KB)"
    )

    audit_no_network_clients()

    with tempfile.TemporaryDirectory(prefix="pandashot_wt08_") as tmp_name:
        tmp = Path(tmp_name)
        extracted = tmp / "portable"
        with zipfile.ZipFile(PORTABLE_ZIP) as zf:
            zf.extractall(extracted)

        app_dir = extracted / "PandaShot"
        exe = app_dir / "pandashot.exe"
        for req in ("pandashot.exe", "tesseract.exe", "tessdata/eng.traineddata", "tessdata/tur.traineddata", "tessdata/fra.traineddata", "LICENSE", "THIRD_PARTY.md", "README.md"):
            if not (app_dir / req).is_file():
                raise RuntimeError(f"Portable zip missing required file: {req}")
        verify_license_files(app_dir, "Portable zip")

        ok, msg = audit_cleanliness(app_dir, check_repo=True)
        if not ok:
            raise RuntimeError(f"Cleanliness audit failed: {msg}")

        # Negative self-test: adding an invented PDF must fail the cleanliness audit
        bad_copy = tmp / "bad_copy"
        shutil.copytree(app_dir, bad_copy)
        (bad_copy / "invented_bad.pdf").write_bytes(b"%PDF-1.7\n")
        if audit_cleanliness(bad_copy, check_repo=False)[0]:
            raise RuntimeError("Negative cleanliness test accepted invented PDF!")
        print(f"Cleanliness audit + negative self-test PASS: {msg}")

        try:
            # 1. Silent per-user NSIS install #1: verify files, licences, execution, and foreign Chrome host preservation on uninstall
            nsis_dest1 = tmp / "nsis_foreign"
            subprocess.run([str(INSTALLER_EXE), "/S", f"/D={nsis_dest1}"], check=True, timeout=60)
            installed_exe = nsis_dest1 / "pandashot.exe"
            if not installed_exe.is_file():
                raise RuntimeError(f"Silent per-user NSIS install did not produce {installed_exe}")
            if (
                not (nsis_dest1 / "tesseract.exe").is_file()
                or not (nsis_dest1 / "tessdata" / "eng.traineddata").is_file()
                or not (nsis_dest1 / "tessdata" / "tur.traineddata").is_file()
                or not (nsis_dest1 / "tessdata" / "fra.traineddata").is_file()
            ):
                raise RuntimeError("NSIS install missing tesseract.exe or tessdata/ (eng/tur/fra)")
            verify_license_files(nsis_dest1, "NSIS install")
            inst_lang_file = nsis_dest1 / "install-language.txt"
            if not inst_lang_file.is_file():
                raise RuntimeError("NSIS install did not write install-language.txt")
            inst_lang_val = inst_lang_file.read_text(encoding="utf-8").strip()
            if inst_lang_val not in ("en", "tr", "fr"):
                raise RuntimeError(f"Unexpected install-language.txt content: {inst_lang_val!r}")
            ok_inst, msg_inst = audit_cleanliness(nsis_dest1, check_repo=False)
            if not ok_inst:
                raise RuntimeError(f"NSIS install cleanliness failed: {msg_inst}")

            # Verify the NSIS-installed binary executes cleanly (DLLs + Tesseract + tessdata)
            nsis_img = tmp / "nsis_smoke.png"
            img = Image.new("RGB", (400, 120), (255, 255, 255))
            draw = ImageDraw.Draw(img)
            draw.text((20, 40), "PandaShot NSIS OK", fill=(0, 0, 0))
            img.save(nsis_img)
            nsis_out = tmp / "nsis_out"
            nsis_run = subprocess.run(
                [str(installed_exe), "--image", str(nsis_img), "--scale", "2", "--out", str(nsis_out)],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if nsis_run.returncode != 0:
                raise RuntimeError(
                    f"NSIS-installed pandashot.exe failed (rc={nsis_run.returncode}): {nsis_run.stderr.strip()}"
                )
            nsis_pdfs = list(nsis_out.glob("*.pdf"))
            if len(nsis_pdfs) != 1:
                raise RuntimeError(f"NSIS-installed run produced {len(nsis_pdfs)} PDFs")
            doc = pdfium.PdfDocument(str(nsis_pdfs[0]))
            try:
                if len(doc) != 1:
                    raise RuntimeError("NSIS-installed PDF did not have 1 page")
            finally:
                doc.close()
            print(f"Per-user silent NSIS install, licences & execution PASS (no admin): {nsis_dest1}")

            # Case A: Chrome host entry pointing to a DIFFERENT PandaShot binary MUST be preserved on uninstall!
            foreign_manifest = tmp / "foreign_chrome_host.json"
            foreign_manifest.write_text(
                json.dumps({"name": "org.pandashot.desktop", "path": r"C:\OtherCopy\pandashot.exe", "type": "stdio"}),
                encoding="utf-8",
            )
            _reg_set_default(CHROME_NMH_KEY, str(foreign_manifest))
            subprocess.run([str(nsis_dest1 / "uninstall.exe"), "/S"], check=False, timeout=30)
            wc.until(
                "NSIS uninstaller removes install-language.txt (case A)",
                lambda: not (nsis_dest1 / "install-language.txt").exists(),
                timeout=15.0,
            )
            if _reg_read_default(CHROME_NMH_KEY) != str(foreign_manifest) or not foreign_manifest.is_file():
                raise RuntimeError("Uninstaller deleted a Chrome native messaging entry belonging to another install!")
            print("NSIS uninstall preserves foreign Chrome host entry PASS.")

            # Case B: Chrome host entry pointing to THIS install's pandashot.exe MUST be removed on uninstall!
            nsis_dest2 = tmp / "nsis_owned"
            subprocess.run([str(INSTALLER_EXE), "/S", f"/D={nsis_dest2}"], check=True, timeout=60)
            owned_manifest = tmp / "owned_chrome_host.json"
            owned_manifest.write_text(
                json.dumps({"name": "org.pandashot.desktop", "path": str(nsis_dest2 / "pandashot.exe"), "type": "stdio"}),
                encoding="utf-8",
            )
            _reg_set_default(CHROME_NMH_KEY, str(owned_manifest))
            subprocess.run([str(nsis_dest2 / "uninstall.exe"), "/S"], check=False, timeout=30)
            wc.until(
                "NSIS uninstaller removes owned Chrome registry key",
                lambda: _reg_read_default(CHROME_NMH_KEY) is None and not owned_manifest.exists(),
                timeout=15.0,
            )
            wc.until(
                "NSIS uninstaller removes Uninstall\\PandaShot key",
                lambda: _reg_read_default(rf"{UNINST_ROOT}\PandaShot") is None,
                timeout=15.0,
            )
            print("NSIS uninstall removes owned Chrome host entry & Uninstall key PASS.")
        finally:
            if prev_chrome_reg is not None:
                _reg_set_default(CHROME_NMH_KEY, prev_chrome_reg)
            else:
                _reg_delete_key(CHROME_NMH_KEY)

        # Run WT02..WT07c + WT10 against the extracted portable binary
        env = os.environ.copy()
        env["PANDASHOT_EXE"] = str(exe)
        for ticket in ("WT02", "WT03A", "WT03B", "WT04", "WT05", "WT06A", "WT06B", "WT07A", "WT07B", "WT07C", "WT10"):
            print(f"--- WT08 running {ticket} against portable {exe} ---")
            subprocess.run(
                ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(wc.REPO_ROOT / "checks" / "run.ps1"), ticket],
                env=env,
                check=True,
            )

    print("Second monitor: NOT TESTED | HDR: NOT TESTED | Real Mac checks: NOT RUN")
    print("Owner steps pending: see docs/plan/windows-owner-checklist.md")
    print("PASS: WT08 Windows release checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
