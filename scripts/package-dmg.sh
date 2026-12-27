#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
APP_SRC="${REPO_ROOT}/src-tauri/target/universal-apple-darwin/release/bundle/macos/PandaShot.app"
OUT_DIR="${REPO_ROOT}/dist-release"
DMG_PATH="${OUT_DIR}/PandaShot.dmg"
INSTALL_DEST="/Applications/PandaShot.app"

if [[ "${1:-}" != "--skip-build" ]]; then
  "${REPO_ROOT}/src-tauri/build-signed.sh"
fi

if [[ ! -d "${APP_SRC}" ]]; then
  echo "ERROR: Built app missing at ${APP_SRC}" >&2
  exit 1
fi

/usr/bin/codesign --verify --deep --strict "${APP_SRC}"

mkdir -p "${OUT_DIR}"
STAGE_DIR="$(mktemp -d)"
MOUNT_DIR=""
cleanup() {
  if [[ -n "${MOUNT_DIR}" && -d "${MOUNT_DIR}" ]]; then
    /usr/bin/hdiutil detach "${MOUNT_DIR}" -quiet || true
  fi
  rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

ditto "${APP_SRC}" "${STAGE_DIR}/PandaShot.app"
ln -s /Applications "${STAGE_DIR}/Applications"

rm -f "${DMG_PATH}"
/usr/bin/hdiutil create \
  -volname "PandaShot" \
  -srcfolder "${STAGE_DIR}" \
  -ov \
  -format UDZO \
  "${DMG_PATH}"

echo "Created DMG: ${DMG_PATH}"

if [[ "${PANDASHOT_SKIP_INSTALL:-0}" == "1" ]]; then
  echo "Skipping /Applications install (PANDASHOT_SKIP_INSTALL=1)."
  exit 0
fi

if [[ -e "${INSTALL_DEST}" ]]; then
  echo "ERROR: ${INSTALL_DEST} already exists; refusing to overwrite (Owner decision 6)." >&2
  exit 1
fi

MOUNT_DIR="$(mktemp -d)"
/usr/bin/hdiutil attach "${DMG_PATH}" -mountpoint "${MOUNT_DIR}" -nobrowse -readonly -quiet
ditto "${MOUNT_DIR}/PandaShot.app" "${INSTALL_DEST}"
/usr/bin/hdiutil detach "${MOUNT_DIR}" -quiet
MOUNT_DIR=""

/usr/bin/codesign --verify --deep --strict "${INSTALL_DEST}"
echo "Installed and verified: ${INSTALL_DEST}"
