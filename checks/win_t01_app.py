"""WT01: Windows app builds, unit tests pass, starts in tray with no window, single-place branding."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import win_client as wc  # noqa: E402


def run_rebrand_copy_test() -> None:
    """Confirm changing productName and identifier in tauri.conf.json rebrands the build."""
    with tempfile.TemporaryDirectory(prefix="pandashot_wt01_rebrand_") as tmp_name:
        tmp = Path(tmp_name)
        tauri_copy = tmp / "src-tauri"
        shutil.copytree(
            wc.REPO_ROOT / "src-tauri",
            tauri_copy,
            ignore=shutil.ignore_patterns("target", "binaries", "resources"),
        )
        # Provide minimal dist/ and top-level license files so tauri_build::build() validates cleanly.
        dist_copy = tmp / "dist"
        shutil.copytree(wc.REPO_ROOT / "dist", dist_copy)
        for doc_name in ("LICENSE", "THIRD_PARTY.md"):
            shutil.copy2(wc.REPO_ROOT / doc_name, tmp / doc_name)
        # Stub sidecar path so tauri_build macro validates config cleanly.
        (tauri_copy / "binaries").mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            wc.REPO_ROOT / "src-tauri" / "binaries" / "tesseract-x86_64-pc-windows-gnu.exe",
            tauri_copy / "binaries" / "tesseract-x86_64-pc-windows-gnu.exe",
        )
        shutil.copytree(
            wc.REPO_ROOT / "src-tauri" / "resources",
            tauri_copy / "resources",
        )

        conf_path = tauri_copy / "tauri.conf.json"
        conf = json.loads(conf_path.read_text(encoding="utf-8"))
        conf["productName"] = "BrandCheckWin"
        conf["identifier"] = "org.brandcheck.win.test"
        conf_path.write_text(json.dumps(conf, indent=2), encoding="utf-8")

        env = wc.get_cargo_env()
        # Reuse compiled dependencies in CARGO_TARGET_DIR; Cargo compiles the copied crate cleanly
        # with its modified tauri.conf.json and reports the exact test executable path via JSON.
        proc = subprocess.run(
            ["cargo", "test", "--lib", "branding", "--no-run", "--message-format=json"],
            cwd=tauri_copy,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        exe_path = None
        for line in proc.stdout.splitlines():
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("reason") == "compiler-artifact" and msg.get("executable"):
                exe_path = Path(msg["executable"])
        if not exe_path or not exe_path.is_file():
            raise RuntimeError("Rebrand test binary not found in cargo JSON output")
        subprocess.run(
            ["cargo", "test", "--lib", "branding"],
            cwd=tauri_copy,
            env=env,
            check=True,
            capture_output=True,
        )
        raw = exe_path.read_bytes()
        if b"BrandCheckWin" not in raw or b"org.brandcheck.win.test" not in raw:
            raise RuntimeError("Rebranded productName/identifier not embedded in compiled binary")
    print("Single-source rebrand test PASS (BrandCheckWin / org.brandcheck.win.test).")


def main() -> int:
    print("=== WT01: Windows app starts in system tray ===")
    env = wc.get_cargo_env()
    if not os.environ.get("PANDASHOT_EXE", "").strip():
        subprocess.run(
            ["cargo", "test"],
            cwd=wc.REPO_ROOT / "src-tauri",
            env=env,
            check=True,
        )
        print("cargo test PASS.")

    exe = wc.get_exe_path()
    if not exe.is_file():
        raise RuntimeError(f"Built pandashot.exe not found: {exe}")

    with tempfile.TemporaryDirectory(prefix="pandashot_wt01_") as tmp_name:
        tmp = Path(tmp_name)
        client = wc.AppClient(exe, tmp / "cfg", tmp / "ctl")
        client.start()
        try:
            time.sleep(5.0)
            if client.proc is None or client.proc.poll() is not None:
                raise RuntimeError("PandaShot did not stay running for 5 seconds.")
            st = client.send({"action": "get_state"})
            if not st.get("ok"):
                raise RuntimeError(f"get_state failed: {st}")
            win_st = client.send({"action": "settings_window"})
            if win_st.get("open"):
                raise RuntimeError("Settings window opened unexpectedly at startup.")
            print("App stays alive 5s with no main window PASS.")
        finally:
            client.quit()

    if not os.environ.get("PANDASHOT_EXE", "").strip():
        run_rebrand_copy_test()

    print("PASS: WT01 Windows tray app check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
