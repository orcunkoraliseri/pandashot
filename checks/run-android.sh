#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TICKET="${1:-}"

if [[ -z "${TICKET}" ]]; then
  echo "Usage: checks/run-android.sh <TICKET>" >&2
  exit 1
fi

export JAVA_HOME="${JAVA_HOME:-$HOME/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export ANDROID_SDK_ROOT="${ANDROID_HOME}"
export PATH="$HOME/.local/bin:${JAVA_HOME}/bin:${ANDROID_HOME}/platform-tools:${ANDROID_HOME}/emulator:${PATH}"

case "${TICKET}" in
  AT00)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t00_trial.py"
    ;;
  AT01)
    uv run --no-project --no-build \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t01_app.py"
    ;;
  AT02)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t02_pdf.py"
    ;;
  AT03a)
    uv run --no-project --no-build \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t03a_ocr.py"
    ;;
  AT03b)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t03b_searchable_pdf.py"
    ;;
  AT04)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t04_share_shot.py"
    ;;
  AT05)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t05_areashot.py"
    ;;
  AT06)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t06_preview_actions.py"
    ;;
  AT07)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t07_settings_i18n.py"
    ;;
  AT08)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t08_release.py"
    ;;
  AT09)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t09_share_sheet.py"
    ;;
  AT10)
    uv run --no-project --no-build \
      --with pikepdf==8.15.1 \
      --with pypdfium2==5.16.1 \
      --with pillow \
      python3 "${ROOT_DIR}/checks/android_t10_widget.py"
    ;;
  *)
    echo "Unknown or unimplemented Android ticket: ${TICKET}" >&2
    exit 1
    ;;
esac
