#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
APP_PATH="${BUILD_DIR}/PandaShotHelperTrial.app"
CONTENTS="${APP_PATH}/Contents"
MACOS_DIR="${CONTENTS}/MacOS"
PARENT_BIN="${MACOS_DIR}/PandaShotHelperTrial"
HELPER_BIN="${MACOS_DIR}/pandashot-helper-trial-worker"
BUNDLE_ID="org.pandashot.t00-helper-trial"
HELPER_ID="org.pandashot.t00-helper-trial.worker"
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
  <string>PandaShotHelperTrial</string>
  <key>CFBundleIdentifier</key>
  <string>${BUNDLE_ID}</string>
  <key>CFBundleName</key>
  <string>PandaShotHelperTrial</string>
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

FRAMEWORKS=(
  -framework AppKit
  -framework CoreGraphics
  -framework CoreMedia
  -framework CoreVideo
  -framework ImageIO
  -framework ScreenCaptureKit
  -framework UniformTypeIdentifiers
)

/usr/bin/swiftc -O -target arm64-apple-macos13.0 "${FRAMEWORKS[@]}" \
  "${BUILD_DIR}/BuildStamp.swift" "${SCRIPT_DIR}/CaptureHelper.swift" \
  -o "${BUILD_DIR}/helper_arm64"
/usr/bin/swiftc -O -target x86_64-apple-macos13.0 "${FRAMEWORKS[@]}" \
  "${BUILD_DIR}/BuildStamp.swift" "${SCRIPT_DIR}/CaptureHelper.swift" \
  -o "${BUILD_DIR}/helper_x86_64"
/usr/bin/lipo -create \
  "${BUILD_DIR}/helper_arm64" "${BUILD_DIR}/helper_x86_64" \
  -output "${HELPER_BIN}"
chmod +x "${HELPER_BIN}"

/usr/bin/swiftc -O -target arm64-apple-macos13.0 "${FRAMEWORKS[@]}" \
  "${BUILD_DIR}/BuildStamp.swift" "${SCRIPT_DIR}/ParentApp.swift" \
  -o "${BUILD_DIR}/parent_arm64"
/usr/bin/swiftc -O -target x86_64-apple-macos13.0 "${FRAMEWORKS[@]}" \
  "${BUILD_DIR}/BuildStamp.swift" "${SCRIPT_DIR}/ParentApp.swift" \
  -o "${BUILD_DIR}/parent_x86_64"
/usr/bin/lipo -create \
  "${BUILD_DIR}/parent_arm64" "${BUILD_DIR}/parent_x86_64" \
  -output "${PARENT_BIN}"
chmod +x "${PARENT_BIN}"

if /usr/bin/security find-identity -v -p codesigning 2>/dev/null | grep -Fq "\"${IDENTITY}\""; then
  /usr/bin/codesign --force --sign "${IDENTITY}" --identifier "${HELPER_ID}" "${HELPER_BIN}"
  /usr/bin/codesign --force --sign "${IDENTITY}" --identifier "${BUNDLE_ID}" "${APP_PATH}"
  /usr/bin/codesign --verify --deep --strict "${APP_PATH}"
  echo "Signed and verified: ${APP_PATH} (stamp=${STAMP})"
else
  echo "ERROR: Signing identity \"${IDENTITY}\" not found." >&2
  exit 1
fi
