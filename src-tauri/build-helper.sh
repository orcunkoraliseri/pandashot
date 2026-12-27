#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="${SCRIPT_DIR}/helper/CaptureHelper.swift"
BIN_DIR="${SCRIPT_DIR}/binaries"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

mkdir -p "${BIN_DIR}"

FRAMEWORKS=(
  -framework AppKit
  -framework CoreGraphics
  -framework CoreMedia
  -framework CoreVideo
  -framework ImageIO
  -framework ScreenCaptureKit
  -framework UniformTypeIdentifiers
)

/usr/bin/swiftc -O -parse-as-library -target arm64-apple-macos13.0 "${FRAMEWORKS[@]}" \
  "${SRC}" -o "${TMP_DIR}/helper_arm64"
/usr/bin/swiftc -O -parse-as-library -target x86_64-apple-macos13.0 "${FRAMEWORKS[@]}" \
  "${SRC}" -o "${TMP_DIR}/helper_x86_64"

cp "${TMP_DIR}/helper_arm64" "${BIN_DIR}/pandashot-capture-helper-aarch64-apple-darwin"
cp "${TMP_DIR}/helper_x86_64" "${BIN_DIR}/pandashot-capture-helper-x86_64-apple-darwin"
/usr/bin/lipo -create \
  "${TMP_DIR}/helper_arm64" "${TMP_DIR}/helper_x86_64" \
  -output "${BIN_DIR}/pandashot-capture-helper-universal-apple-darwin"
chmod +x "${BIN_DIR}/pandashot-capture-helper-"*

echo "Built universal capture helper in ${BIN_DIR}"
