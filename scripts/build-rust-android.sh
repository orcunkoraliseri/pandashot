#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANDROID_SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
NDK_HOME="${ANDROID_NDK_HOME:-}"
if [[ -z "$NDK_HOME" && -d "${ANDROID_SDK}/ndk" ]]; then
  NDK_HOME="$(find "${ANDROID_SDK}/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n 1)"
fi
if [[ -z "$NDK_HOME" || ! -d "$NDK_HOME" ]]; then
  echo "ERROR: Android NDK not found under ${ANDROID_SDK}/ndk" >&2
  exit 1
fi

BIN="${NDK_HOME}/toolchains/llvm/prebuilt/darwin-x86_64/bin"
export CC_aarch64_linux_android="${BIN}/aarch64-linux-android29-clang"
export AR_aarch64_linux_android="${BIN}/llvm-ar"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="${BIN}/aarch64-linux-android29-clang"
export CC_armv7_linux_androideabi="${BIN}/armv7a-linux-androideabi29-clang"
export AR_armv7_linux_androideabi="${BIN}/llvm-ar"
export CARGO_TARGET_ARMV7_LINUX_ANDROIDEABI_LINKER="${BIN}/armv7a-linux-androideabi29-clang"
export RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384"

cd "${ROOT_DIR}/android/rust-jni"
cargo build --release --target aarch64-linux-android
cargo build --release --target armv7-linux-androideabi

OUT_ARM64="${ROOT_DIR}/android/app/src/main/jniLibs/arm64-v8a"
OUT_ARMV7="${ROOT_DIR}/android/app/src/main/jniLibs/armeabi-v7a"
mkdir -p "$OUT_ARM64" "$OUT_ARMV7"
cp target/aarch64-linux-android/release/libpandashot_core.so "${OUT_ARM64}/libpandashot_core.so"
cp target/armv7-linux-androideabi/release/libpandashot_core.so "${OUT_ARMV7}/libpandashot_core.so"

echo "=== Verifying libpandashot_core.so ELF alignment & dependencies ==="
for so in "${OUT_ARM64}/libpandashot_core.so" "${OUT_ARMV7}/libpandashot_core.so"; do
  echo "--- ${so} ---"
  "${BIN}/llvm-readelf" -l "$so" | grep LOAD
  "${BIN}/llvm-readelf" -d "$so" | grep NEEDED
done
echo "Built Android Rust core libraries cleanly."
