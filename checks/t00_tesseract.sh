#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TESS_BIN="${ROOT_DIR}/spike/tesseract-out/bin/tesseract"

if [[ ! -x "${TESS_BIN}" ]]; then
  echo "=== T00(d): Building universal Tesseract from source ==="
  chmod +x "${ROOT_DIR}/scripts/build-tesseract.sh"
  "${ROOT_DIR}/scripts/build-tesseract.sh"
fi

check_universal_arch() {
  local bin_path="$1"
  local archs
  archs="$(lipo -archs "$bin_path")"
  if [[ ! " ${archs} " =~ " arm64 " ]] || [[ ! " ${archs} " =~ " x86_64 " ]]; then
    echo "ARCH CHECK FAILED for ${bin_path}: got '${archs}'" >&2
    return 1
  fi
  return 0
}

check_otool_libs() {
  local otool_text="$1"
  local bad_lines
  bad_lines="$(printf '%s\n' "$otool_text" | tail -n +2 | awk '{print $1}' | grep -v -E '^(/usr/lib/|/System/Library/)' || true)"
  if [[ -n "$bad_lines" ]]; then
    echo "DISALLOWED DYLIB DEPENDENCY:" >&2
    echo "$bad_lines" >&2
    return 1
  fi
  return 0
}

check_minos_text() {
  local otool_load_text="$1"
  local minos
  minos="$(printf '%s\n' "$otool_load_text" | awk '/LC_BUILD_VERSION/{f=1} f && $1=="minos"{print $2; exit}')"
  if [[ "$minos" != "13.0" ]]; then
    echo "MINOS CHECK FAILED: expected 13.0, got '${minos}'" >&2
    return 1
  fi
  return 0
}

echo "=== T00(d): Inspecting universal Tesseract binary ==="
echo "lipo -archs: $(lipo -archs "${TESS_BIN}")"
check_universal_arch "${TESS_BIN}"

for arch in arm64 x86_64; do
  echo "--- otool -arch ${arch} -L ---"
  OTOOL_L="$(otool -arch "$arch" -L "${TESS_BIN}")"
  echo "$OTOOL_L"
  check_otool_libs "$OTOOL_L"

  OTOOL_LOAD="$(otool -arch "$arch" -l "${TESS_BIN}")"
  check_minos_text "$OTOOL_LOAD"
  echo "otool -arch ${arch} -l minos: 13.0"
done

# Negative self-tests.
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

THIN_BIN="${TMP_DIR}/tesseract_arm64"
lipo -thin arm64 "${TESS_BIN}" -output "${THIN_BIN}"
if check_universal_arch "${THIN_BIN}" 2>/dev/null; then
  echo "FAIL: Negative self-test failed — single-arch binary was accepted." >&2
  exit 1
fi
if check_otool_libs $'bin:\n\t/opt/homebrew/lib/libpng16.16.dylib (compatibility version 1.0.0)' 2>/dev/null; then
  echo "FAIL: Negative self-test failed — /opt/homebrew dylib was accepted." >&2
  exit 1
fi
if check_minos_text $'cmd LC_BUILD_VERSION\n    minos 14.0' 2>/dev/null; then
  echo "FAIL: Negative self-test failed — minos 14.0 was accepted." >&2
  exit 1
fi
echo "Negative self-tests PASS: rejected single-arch, /opt/homebrew dylib, and minos 14.0."

echo "=== T00(d): Running OCR benchmark ==="
uv run --no-project --no-build --with pillow python3 "${ROOT_DIR}/checks/t00_ocr.py"

echo "PASS: T00(d) Tesseract universal build checks and OCR measurements complete."
