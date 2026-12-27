#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONF_PATH="${SCRIPT_DIR}/tauri.conf.json"
ICON_DIR="${SCRIPT_DIR}/icons"
IDENTITY="${PANDASHOT_SIGN_IDENTITY:-pdfShot Local Dev}"

if [[ ! -f "${ICON_DIR}/icon.icns" || ! -f "${ICON_DIR}/32x32.png" || ! -f "${ICON_DIR}/128x128.png" || ! -f "${ICON_DIR}/tray-idle.png" || ! -f "${ICON_DIR}/tray-busy.png" ]]; then
  "${SCRIPT_DIR}/make-icons.sh"
fi

if [[ -f "${SCRIPT_DIR}/helper/CaptureHelper.swift" ]]; then
  if [[ ! -f "${SCRIPT_DIR}/binaries/pandashot-capture-helper-universal-apple-darwin" || "${SCRIPT_DIR}/helper/CaptureHelper.swift" -nt "${SCRIPT_DIR}/binaries/pandashot-capture-helper-universal-apple-darwin" ]]; then
    "${SCRIPT_DIR}/build-helper.sh"
  fi
fi

PRODUCT_NAME="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["productName"])' "${CONF_PATH}")"
BUNDLE_ID="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["identifier"])' "${CONF_PATH}")"

cd "${REPO_ROOT}"
if [[ ! -d node_modules ]]; then
  npm install
fi

MACOSX_DEPLOYMENT_TARGET=13.0 npx tauri build --target universal-apple-darwin --bundles app

APP_PATH="${SCRIPT_DIR}/target/universal-apple-darwin/release/bundle/macos/${PRODUCT_NAME}.app"
if [[ ! -d "${APP_PATH}" ]]; then
  echo "ERROR: Built app not found at ${APP_PATH}" >&2
  exit 1
fi

if /usr/bin/security find-identity -v -p codesigning 2>/dev/null | grep -Fq "\"${IDENTITY}\""; then
  if [[ -f "${APP_PATH}/Contents/MacOS/tesseract" ]]; then
    /usr/bin/codesign --force --sign "${IDENTITY}" --identifier "${BUNDLE_ID}.tesseract" \
      "${APP_PATH}/Contents/MacOS/tesseract"
  fi
  if [[ -f "${APP_PATH}/Contents/MacOS/pandashot-capture-helper" ]]; then
    /usr/bin/codesign --force --sign "${IDENTITY}" --identifier "${BUNDLE_ID}.capture-helper" \
      "${APP_PATH}/Contents/MacOS/pandashot-capture-helper"
  fi
  /usr/bin/codesign --force --sign "${IDENTITY}" --identifier "${BUNDLE_ID}" "${APP_PATH}"
  /usr/bin/codesign --verify --deep --strict "${APP_PATH}"
  echo "Signed and verified: ${APP_PATH} (id=${BUNDLE_ID})"
else
  echo "NOTICE: Signing identity \"${IDENTITY}\" not found; app left unsigned at ${APP_PATH}" >&2
fi
