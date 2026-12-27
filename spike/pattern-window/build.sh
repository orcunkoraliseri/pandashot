#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
mkdir -p "${BUILD_DIR}"

/usr/bin/swiftc \
  -O \
  -target arm64-apple-macos13.0 \
  -framework AppKit \
  -framework CoreGraphics \
  "${SCRIPT_DIR}/PatternWindow.swift" \
  -o "${BUILD_DIR}/pattern-window"

echo "Built ${BUILD_DIR}/pattern-window"
