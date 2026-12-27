#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TICKET="${1:-}"

if [[ -z "${TICKET}" ]]; then
  echo "Usage: checks/run.sh <TICKET>" >&2
  exit 1
fi

run_t00() {
  local status_tauri="PENDING"
  local status_tesseract="PENDING"
  local status_capture="PENDING"
  local status_panel="PENDING"
  local status_owner_panel="WAITING (OWNER)"
  local has_fail=0
  local has_wait=0

  echo "=========================================="
  echo "Running checks for T00"
  echo "=========================================="

  if "${ROOT_DIR}/checks/t00_tauri.sh"; then
    status_tauri="PASS"
  else
    status_tauri="FAIL"
    has_fail=1
  fi
  echo

  if "${ROOT_DIR}/checks/t00_tesseract.sh"; then
    status_tesseract="PASS"
  else
    status_tesseract="FAIL"
    has_fail=1
  fi
  echo

  local cap_rc=0
  uv run --no-project --no-build --with pillow python3 "${ROOT_DIR}/checks/t00_capture.py" || cap_rc=$?
  if [[ "${cap_rc}" -eq 0 ]]; then
    status_capture="PASS"
  elif [[ "${cap_rc}" -eq 2 ]]; then
    status_capture="WAITING (OWNER)"
    has_wait=1
  else
    status_capture="FAIL"
    has_fail=1
  fi
  echo

  if uv run --no-project --no-build --with pillow python3 "${ROOT_DIR}/checks/t00_panel.py"; then
    status_panel="PASS"
  else
    status_panel="FAIL"
    has_fail=1
  fi
  echo

  echo "=========================================="
  echo "T00 Summary"
  echo "=========================================="
  printf "  T00(a) Tauri universal build & start : %s\n" "${status_tauri}"
  printf "  T00(d) Tesseract build & OCR bench   : %s\n" "${status_tesseract}"
  printf "  T00(b) Capture, exclusion & resign   : %s\n" "${status_capture}"
  printf "  T00(c) NSPanel automated check       : %s\n" "${status_panel}"
  printf "  T00(c) OWNER full-screen confirmation: %s\n" "${status_owner_panel}"
  echo "=========================================="

  if [[ "${has_fail}" -ne 0 ]]; then
    echo "Result: FAIL"
    exit 1
  fi
  if [[ "${has_wait}" -ne 0 ]]; then
    echo "Result: WAITING (prerequisites/OWNER steps incomplete)"
    exit 2
  fi
  echo "Result: automated T00 checks PASSED; OWNER full-screen panel check still WAITING."
  exit 0
}

case "${TICKET}" in
  T00)
    run_t00
    ;;
  T01)
    uv run --no-project --no-build --with pillow python3 "${ROOT_DIR}/checks/t01_app.py"
    ;;
  T02)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t02_pdf.py"
    ;;
  T03a)
    uv run --no-project --no-build --with pillow python3 "${ROOT_DIR}/checks/t03a_ocr.py"
    ;;
  T03b)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t03b_searchable_pdf.py"
    ;;
  T04)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t04_screenshot.py"
    ;;
  T05)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t05_areashot.py"
    ;;
  T06a)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t06a_shot_button.py"
    ;;
  T06b)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t06b_toolbar_shortcut.py"
    ;;
  T07a)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t07a_preview.py"
    ;;
  T07b)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t07b_settings_recovery.py"
    ;;
  T07c)
    uv run --no-project --no-build --with pillow python3 "${ROOT_DIR}/checks/t07c_formats.py"
    ;;
  T08)
    uv run --no-project --no-build --with pikepdf==8.15.1 --with pypdfium2==5.16.1 --with pillow python3 "${ROOT_DIR}/checks/t08_release.py"
    ;;
  *)
    echo "Unknown or unimplemented ticket: ${TICKET}" >&2
    exit 1
    ;;
esac
