#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
APP_PATH="${BUILD_DIR}/PandaShotCaptureTrial.app"
CONTENTS="${APP_PATH}/Contents"
MACOS_DIR="${CONTENTS}/MacOS"
BIN_PATH="${MACOS_DIR}/PandaShotCaptureTrial"
BUNDLE_ID="org.pandashot.t00-capture-trial"
IDENTITY="${PANDASHOT_SIGN_IDENTITY:-pdfShot Local Dev}"

mkdir -p "${MACOS_DIR}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)-$(/usr/bin/uuidgen)"
cat > "${BUILD_DIR}/BuildStamp.swift" <<EOF
let kBuildStamp = "${STAMP}"
EOF

cat > "${CONTENTS}/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key>
  <string>PandaShotCaptureTrial</string>
  <key>CFBundleIdentifier</key>
  <string>${BUNDLE_ID}</string>
  <key>CFBundleName</key>
  <string>PandaShotCaptureTrial</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>0.0.1</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
EOF

/usr/bin/swiftc \
  -O \
  -target arm64-apple-macos13.0 \
  -framework AppKit \
  -framework CoreGraphics \
  -framework CoreMedia \
  -framework CoreVideo \
  -framework ImageIO \
  -framework ScreenCaptureKit \
  -framework UniformTypeIdentifiers \
  "${BUILD_DIR}/BuildStamp.swift" \
  "${SCRIPT_DIR}/CaptureTrial.swift" \
  -o "${BUILD_DIR}/PandaShotCaptureTrial_arm64"

/usr/bin/swiftc \
  -O \
  -target x86_64-apple-macos13.0 \
  -framework AppKit \
  -framework CoreGraphics \
  -framework CoreMedia \
  -framework CoreVideo \
  -framework ImageIO \
  -framework ScreenCaptureKit \
  -framework UniformTypeIdentifiers \
  "${BUILD_DIR}/BuildStamp.swift" \
  "${SCRIPT_DIR}/CaptureTrial.swift" \
  -o "${BUILD_DIR}/PandaShotCaptureTrial_x86_64"

/usr/bin/lipo -create \
  "${BUILD_DIR}/PandaShotCaptureTrial_arm64" \
  "${BUILD_DIR}/PandaShotCaptureTrial_x86_64" \
  -output "${BIN_PATH}"
chmod +x "${BIN_PATH}"

if /usr/bin/security find-identity -v -p codesigning 2>/dev/null | grep -Fq "\"${IDENTITY}\""; then
  echo "Signing ${APP_PATH} with \"${IDENTITY}\"..."
  /usr/bin/codesign --force --deep --sign "${IDENTITY}" --identifier "${BUNDLE_ID}" "${APP_PATH}"
  /usr/bin/codesign --verify --deep --strict "${APP_PATH}"
  echo "Signed and verified: ${APP_PATH}"
else
  echo "NOTICE: Signing identity \"${IDENTITY}\" not found; built unsigned app at ${APP_PATH}."
  echo "Run ./scripts/make-dev-cert.sh (OWNER step), then re-run this script to sign."
fi
