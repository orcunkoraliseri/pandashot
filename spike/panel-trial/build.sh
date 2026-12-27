#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
APP_PATH="${BUILD_DIR}/PandaShotPanelTrial.app"
CONTENTS="${APP_PATH}/Contents"
MACOS_DIR="${CONTENTS}/MacOS"
BIN_PATH="${MACOS_DIR}/PandaShotPanelTrial"
BUNDLE_ID="org.pandashot.t00-panel-trial"

mkdir -p "${MACOS_DIR}"

cat > "${CONTENTS}/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key>
  <string>PandaShotPanelTrial</string>
  <key>CFBundleIdentifier</key>
  <string>${BUNDLE_ID}</string>
  <key>CFBundleName</key>
  <string>PandaShotPanelTrial</string>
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
  "${SCRIPT_DIR}/PanelTrial.swift" \
  -o "${BUILD_DIR}/PandaShotPanelTrial_arm64"

/usr/bin/swiftc \
  -O \
  -target x86_64-apple-macos13.0 \
  -framework AppKit \
  -framework CoreGraphics \
  "${SCRIPT_DIR}/PanelTrial.swift" \
  -o "${BUILD_DIR}/PandaShotPanelTrial_x86_64"

/usr/bin/lipo -create \
  "${BUILD_DIR}/PandaShotPanelTrial_arm64" \
  "${BUILD_DIR}/PandaShotPanelTrial_x86_64" \
  -output "${BIN_PATH}"
chmod +x "${BIN_PATH}"

echo "Built ${APP_PATH}"
