#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SPIKE_DIR="${ROOT_DIR}/spike/tauri-trial"
APP_PATH="${SPIKE_DIR}/src-tauri/target/universal-apple-darwin/release/bundle/macos/PandaShotT00Trial.app"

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

check_minos_13() {
  local bin_path="$1"
  local arch="$2"
  local minos
  minos="$(otool -arch "$arch" -l "$bin_path" | awk '/LC_BUILD_VERSION/{f=1} f && $1=="minos"{print $2; exit}')"
  if [[ "$minos" != "13.0" ]]; then
    echo "MINOS CHECK FAILED for ${bin_path} (${arch}): expected 13.0, got '${minos}'" >&2
    return 1
  fi
  return 0
}

echo "=== T00(a): Building minimal Tauri 2 universal app ==="
chmod +x "${SPIKE_DIR}/build.sh"
"${SPIKE_DIR}/build.sh"

if [[ ! -d "${APP_PATH}" ]]; then
  echo "FAIL: App bundle not found at ${APP_PATH}" >&2
  exit 1
fi

INFO_PLIST="${APP_PATH}/Contents/Info.plist"
EXEC_NAME="$(/usr/bin/plutil -extract CFBundleExecutable raw "${INFO_PLIST}")"
BIN_PATH="${APP_PATH}/Contents/MacOS/${EXEC_NAME}"
LS_MIN="$(/usr/bin/plutil -extract LSMinimumSystemVersion raw "${INFO_PLIST}")"

echo "Binary: ${BIN_PATH}"
echo "lipo -archs: $(lipo -archs "${BIN_PATH}")"
check_universal_arch "${BIN_PATH}"

if [[ "${LS_MIN}" != "13.0" ]]; then
  echo "FAIL: Info.plist LSMinimumSystemVersion expected 13.0, got ${LS_MIN}" >&2
  exit 1
fi
echo "Info.plist LSMinimumSystemVersion: ${LS_MIN}"

check_minos_13 "${BIN_PATH}" arm64
check_minos_13 "${BIN_PATH}" x86_64
echo "otool -l minos: arm64=13.0, x86_64=13.0"

TMP_DIR="$(mktemp -d)"
cleanup() {
  if [[ -n "${APP_PID:-}" ]] && kill -0 "${APP_PID}" 2>/dev/null; then
    kill "${APP_PID}" 2>/dev/null || true
    wait "${APP_PID}" 2>/dev/null || true
  fi
  if [[ -n "${X64_PID:-}" ]] && kill -0 "${X64_PID}" 2>/dev/null; then
    kill "${X64_PID}" 2>/dev/null || true
    wait "${X64_PID}" 2>/dev/null || true
  fi
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

# Negative self-test: thin binary must fail check_universal_arch.
THIN_BIN="${TMP_DIR}/thin_arm64"
lipo -thin arm64 "${BIN_PATH}" -output "${THIN_BIN}"
if check_universal_arch "${THIN_BIN}" 2>/dev/null; then
  echo "FAIL: Negative self-test failed — single-arch binary was accepted." >&2
  exit 1
fi
echo "Negative self-test PASS: single-arch binary rejected by arch check."

# Native app bundle startup check.
SMOKE_FILE="${TMP_DIR}/smoke_native.txt"
/usr/bin/open -n "${APP_PATH}" --args --smoke-out "${SMOKE_FILE}"
FOUND=0
for _ in $(seq 1 40); do
  if [[ -f "${SMOKE_FILE}" ]] && grep -q "started" "${SMOKE_FILE}"; then
    FOUND=1
    break
  fi
  sleep 0.25
done
if [[ "${FOUND}" -ne 1 ]]; then
  echo "FAIL: Native Tauri app did not write smoke marker within 10s." >&2
  exit 1
fi

sleep 2
APP_PID="$(pgrep -f "${BIN_PATH}" | head -n 1 || true)"
if [[ -z "${APP_PID}" ]] || ! kill -0 "${APP_PID}" 2>/dev/null; then
  echo "FAIL: Native Tauri app exited prematurely within 2s." >&2
  exit 1
fi
kill "${APP_PID}" 2>/dev/null || true
for _ in $(seq 1 20); do
  if ! kill -0 "${APP_PID}" 2>/dev/null; then
    break
  fi
  sleep 0.1
done
APP_PID=""
echo "Native app startup PASS (lived >= 2s and exited cleanly)."

# Rosetta x86_64 startup check.
SMOKE_FILE_X64="${TMP_DIR}/smoke_x86_64.txt"
arch -x86_64 "${BIN_PATH}" --smoke-out "${SMOKE_FILE_X64}" &
X64_PID=$!
FOUND_X64=0
for _ in $(seq 1 40); do
  if [[ -f "${SMOKE_FILE_X64}" ]] && grep -q "started" "${SMOKE_FILE_X64}"; then
    FOUND_X64=1
    break
  fi
  if ! kill -0 "${X64_PID}" 2>/dev/null; then
    break
  fi
  sleep 0.25
done
if [[ "${FOUND_X64}" -ne 1 ]]; then
  echo "FAIL: Rosetta x86_64 Tauri binary did not write smoke marker within 10s." >&2
  exit 1
fi
kill "${X64_PID}" 2>/dev/null || true
wait "${X64_PID}" 2>/dev/null || true
X64_PID=""
echo "Rosetta x86_64 startup PASS."

echo "PASS: T00(a) Tauri 2 universal build and startup verified."
