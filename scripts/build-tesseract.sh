#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="${ROOT_DIR}/spike/tesseract-work"
OUT_DIR="${ROOT_DIR}/spike/tesseract-out"

VERIFY_ONLY=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --work-dir)
      WORK_DIR="$2"
      shift 2
      ;;
    --out-dir)
      OUT_DIR="$2"
      shift 2
      ;;
    --verify-only)
      VERIFY_ONLY=1
      shift
      ;;
    *)
      echo "Unknown option: $1" >&2
      echo "Usage: $0 [--work-dir DIR] [--out-dir DIR] [--verify-only]" >&2
      exit 1
      ;;
  esac
done

CMAKE_BIN="$(command -v cmake || true)"
NINJA_BIN="$(command -v ninja || true)"
if [[ -z "$CMAKE_BIN" || -z "$NINJA_BIN" ]]; then
  echo "ERROR: cmake and ninja must be installed and on PATH." >&2
  exit 1
fi

# Isolate build environment from Homebrew and Miniconda libraries.
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
unset PKG_CONFIG_PATH PKG_CONFIG_LIBDIR CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH \
  LIBRARY_PATH DYLD_LIBRARY_PATH CMAKE_PREFIX_PATH CFLAGS CXXFLAGS LDFLAGS || true

CURL="/usr/bin/curl"
TAR="/usr/bin/tar"
LIPO="/usr/bin/lipo"
SYSCTL="/usr/sbin/sysctl"
JOBS="$("$SYSCTL" -n hw.ncpu 2>/dev/null || echo 4)"

ZLIB_VER="1.3.1"
LIBPNG_VER="1.6.44"
LEPT_VER="1.85.0"
TESS_VER="5.5.0"
TESSDATA_TAG="4.1.0"

ZLIB_URL="https://github.com/madler/zlib/releases/download/v${ZLIB_VER}/zlib-${ZLIB_VER}.tar.gz"
LIBPNG_URL="https://github.com/pnggroup/libpng/archive/refs/tags/v${LIBPNG_VER}.tar.gz"
LEPT_URL="https://github.com/DanBloomberg/leptonica/releases/download/${LEPT_VER}/leptonica-${LEPT_VER}.tar.gz"
TESS_URL="https://github.com/tesseract-ocr/tesseract/archive/refs/tags/${TESS_VER}.tar.gz"
ENG_URL="https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/${TESSDATA_TAG}/eng.traineddata"
TUR_URL="https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/${TESSDATA_TAG}/tur.traineddata"
FRA_URL="https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/${TESSDATA_TAG}/fra.traineddata"

ZLIB_SHA256="9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23"
LIBPNG_SHA256="0ef5b633d0c65f780c4fced27ff832998e71478c13b45dfb6e94f23a82f64f7c"
LEPT_SHA256="3745ae3bf271a6801a2292eead83ac926e3a9bc1bf622e9cd4dd0f3786e17205"
TESS_SHA256="f2fb34ca035b6d087a42875a35a7a5c4155fa9979c6132365b1e5a28ebc3fc11"
ENG_SHA256="7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"
TUR_SHA256="7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7"
FRA_SHA256="ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"

DL_DIR="${WORK_DIR}/downloads"
SRC_DIR="${WORK_DIR}/src"
mkdir -p "${DL_DIR}" "${SRC_DIR}" "${OUT_DIR}/bin" "${OUT_DIR}/tessdata"

verify_sha256() {
  local file="$1"
  local expected="$2"
  local actual
  actual="$(/usr/bin/shasum -a 256 "$file" | awk '{print $1}')"
  if [[ "$actual" != "$expected" ]]; then
    echo "ERROR: SHA-256 mismatch for $(basename "$file"): expected ${expected}, got ${actual}" >&2
    return 1
  fi
  echo "Verified SHA-256: $(basename "$file")"
}

download_if_missing() {
  local url="$1"
  local dest="$2"
  local expected_sha="$3"
  if [[ -f "$dest" && -s "$dest" ]]; then
    if ! verify_sha256 "$dest" "$expected_sha"; then
      echo "ERROR: Cached download failed checksum verification: $dest" >&2
      exit 1
    fi
    return 0
  fi
  echo "Downloading $(basename "$dest")..."
  "$CURL" -fSL --retry 3 --output "${dest}.tmp" "$url"
  if ! verify_sha256 "${dest}.tmp" "$expected_sha"; then
    rm -f "${dest}.tmp"
    exit 1
  fi
  mv "${dest}.tmp" "$dest"
}

extract_if_missing() {
  local archive="$1"
  local target_dir="$2"
  if [[ -d "$target_dir" ]]; then
    return 0
  fi
  mkdir -p "$target_dir"
  "$TAR" -xzf "$archive" -C "$target_dir" --strip-components=1
}

download_if_missing "$ZLIB_URL" "${DL_DIR}/zlib-${ZLIB_VER}.tar.gz" "$ZLIB_SHA256"
download_if_missing "$LIBPNG_URL" "${DL_DIR}/libpng-${LIBPNG_VER}.tar.gz" "$LIBPNG_SHA256"
download_if_missing "$LEPT_URL" "${DL_DIR}/leptonica-${LEPT_VER}.tar.gz" "$LEPT_SHA256"
download_if_missing "$TESS_URL" "${DL_DIR}/tesseract-${TESS_VER}.tar.gz" "$TESS_SHA256"
download_if_missing "$ENG_URL" "${DL_DIR}/eng.traineddata" "$ENG_SHA256"
download_if_missing "$TUR_URL" "${DL_DIR}/tur.traineddata" "$TUR_SHA256"
download_if_missing "$FRA_URL" "${DL_DIR}/fra.traineddata" "$FRA_SHA256"

if [[ "$VERIFY_ONLY" -eq 1 ]]; then
  echo "All download checksums verified."
  exit 0
fi

extract_if_missing "${DL_DIR}/zlib-${ZLIB_VER}.tar.gz" "${SRC_DIR}/zlib"
extract_if_missing "${DL_DIR}/libpng-${LIBPNG_VER}.tar.gz" "${SRC_DIR}/libpng"
extract_if_missing "${DL_DIR}/leptonica-${LEPT_VER}.tar.gz" "${SRC_DIR}/leptonica"
extract_if_missing "${DL_DIR}/tesseract-${TESS_VER}.tar.gz" "${SRC_DIR}/tesseract"

IGNORE_PREFIXES="/opt/homebrew;/usr/local;${HOME}/miniconda3"
SDK_PATH="$(/usr/bin/xcrun --show-sdk-path)"

build_arch() {
  local arch="$1"
  local stage="${WORK_DIR}/stage-${arch}"
  local build_root="${WORK_DIR}/build-${arch}"
  mkdir -p "$stage" "$build_root"

  local common_args=(
    -G Ninja
    "-DCMAKE_MAKE_PROGRAM=${NINJA_BIN}"
    -DCMAKE_BUILD_TYPE=Release
    "-DCMAKE_INSTALL_PREFIX=${stage}"
    "-DCMAKE_PREFIX_PATH=${stage}"
    "-DCMAKE_OSX_ARCHITECTURES=${arch}"
    -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0
    "-DCMAKE_OSX_SYSROOT=${SDK_PATH}"
    -DCMAKE_SYSTEM_NAME=Darwin
    "-DCMAKE_SYSTEM_PROCESSOR=${arch}"
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
    "-DCMAKE_IGNORE_PREFIX_PATH=${IGNORE_PREFIXES}"
    -DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=TRUE
    -DPKG_CONFIG_EXECUTABLE=FALSE
    -DBUILD_SHARED_LIBS=OFF
  )

  echo "=== [${arch}] Building zlib ${ZLIB_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/zlib" -B "${build_root}/zlib" "${common_args[@]}" \
    -DZLIB_BUILD_EXAMPLES=OFF
  "$CMAKE_BIN" --build "${build_root}/zlib" --parallel "$JOBS"
  "$CMAKE_BIN" --install "${build_root}/zlib"
  # Remove any shared zlib artifacts so downstream links libz.a statically.
  rm -f "${stage}/lib"/libz*.dylib
  if [[ ! -f "${stage}/lib/libz.a" ]]; then
    echo "ERROR: ${stage}/lib/libz.a missing after zlib build" >&2
    exit 1
  fi

  local neon_flag="off"
  if [[ "$arch" == "arm64" ]]; then
    neon_flag="on"
  fi

  echo "=== [${arch}] Building libpng ${LIBPNG_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/libpng" -B "${build_root}/libpng" "${common_args[@]}" \
    -DPNG_SHARED=OFF \
    -DPNG_STATIC=ON \
    -DPNG_TESTS=OFF \
    -DPNG_TOOLS=OFF \
    -DPNG_FRAMEWORK=OFF \
    "-DPNG_ARM_NEON=${neon_flag}" \
    "-DZLIB_ROOT=${stage}" \
    "-DZLIB_INCLUDE_DIR=${stage}/include" \
    "-DZLIB_LIBRARY=${stage}/lib/libz.a"
  "$CMAKE_BIN" --build "${build_root}/libpng" --parallel "$JOBS"
  "$CMAKE_BIN" --install "${build_root}/libpng"
  rm -f "${stage}/lib"/libpng*.dylib

  local png_lib="${stage}/lib/libpng.a"
  if [[ ! -f "$png_lib" ]]; then
    png_lib="${stage}/lib/libpng16.a"
  fi
  if [[ ! -f "$png_lib" ]]; then
    echo "ERROR: static libpng archive not found in ${stage}/lib" >&2
    exit 1
  fi

  echo "=== [${arch}] Building leptonica ${LEPT_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/leptonica" -B "${build_root}/leptonica" \
    "${common_args[@]}" \
    -DBUILD_PROG=OFF \
    -DSW_BUILD=OFF \
    -DENABLE_ZLIB=ON \
    -DENABLE_PNG=ON \
    -DENABLE_GIF=OFF \
    -DENABLE_JPEG=OFF \
    -DENABLE_TIFF=OFF \
    -DENABLE_WEBP=OFF \
    -DENABLE_OPENJPEG=OFF \
    "-DZLIB_INCLUDE_DIR=${stage}/include" \
    "-DZLIB_LIBRARY=${stage}/lib/libz.a" \
    "-DPNG_PNG_INCLUDE_DIR=${stage}/include" \
    "-DPNG_LIBRARY=${png_lib}"
  "$CMAKE_BIN" --build "${build_root}/leptonica" --parallel "$JOBS"
  "$CMAKE_BIN" --install "${build_root}/leptonica"
  rm -f "${stage}/lib"/liblept*.dylib

  local lept_dir="${stage}/lib/cmake/leptonica"
  if [[ ! -d "$lept_dir" ]]; then
    lept_dir="${stage}/cmake"
  fi

  local arch_tess_flags=()
  if [[ "$arch" == "arm64" ]]; then
    arch_tess_flags=(
      -DHAVE_NEON=ON
      -DHAVE_SSE4_1=OFF
      -DHAVE_AVX=OFF
      -DHAVE_AVX2=OFF
      -DHAVE_AVX512F=OFF
      -DHAVE_FMA=OFF
    )
  else
    arch_tess_flags=(
      -DHAVE_NEON=OFF
    )
  fi

  echo "=== [${arch}] Building tesseract ${TESS_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/tesseract" -B "${build_root}/tesseract" \
    "${common_args[@]}" \
    "${arch_tess_flags[@]}" \
    -DBUILD_TRAINING_TOOLS=OFF \
    -DBUILD_TESTS=OFF \
    -DSW_BUILD=OFF \
    -DOPENMP_BUILD=OFF \
    -DDISABLE_CURL=ON \
    -DDISABLE_ARCHIVE=ON \
    -DDISABLE_TIFF=ON \
    -DLEPT_TIFF_RESULT=1 \
    -DLEPT_TIFF_RESULT__TRYRUN_OUTPUT="" \
    -DGRAPHICS_DISABLED=ON \
    -DDISABLED_LEGACY_ENGINE=ON \
    -DENABLE_LTO=OFF \
    -DENABLE_NATIVE=OFF \
    -DCMAKE_DISABLE_FIND_PACKAGE_ICU=TRUE \
    -DCMAKE_DISABLE_FIND_PACKAGE_LibArchive=TRUE \
    -DCMAKE_DISABLE_FIND_PACKAGE_CURL=TRUE \
    -DCMAKE_DISABLE_FIND_PACKAGE_TIFF=TRUE \
    -DCMAKE_DISABLE_FIND_PACKAGE_OpenCL=TRUE \
    "-DLeptonica_DIR=${lept_dir}" \
    "-DZLIB_INCLUDE_DIR=${stage}/include" \
    "-DZLIB_LIBRARY=${stage}/lib/libz.a" \
    "-DPNG_PNG_INCLUDE_DIR=${stage}/include" \
    "-DPNG_LIBRARY=${png_lib}"
  "$CMAKE_BIN" --build "${build_root}/tesseract" --parallel "$JOBS"
  "$CMAKE_BIN" --install "${build_root}/tesseract"

  if [[ ! -x "${stage}/bin/tesseract" ]]; then
    echo "ERROR: ${stage}/bin/tesseract missing after build" >&2
    exit 1
  fi
}

build_arch arm64
build_arch x86_64

echo "=== Combining universal binary with lipo ==="
"$LIPO" -create \
  "${WORK_DIR}/stage-arm64/bin/tesseract" \
  "${WORK_DIR}/stage-x86_64/bin/tesseract" \
  -output "${OUT_DIR}/bin/tesseract"
chmod +x "${OUT_DIR}/bin/tesseract"

cp "${DL_DIR}/eng.traineddata" "${OUT_DIR}/tessdata/eng.traineddata"
cp "${DL_DIR}/tur.traineddata" "${OUT_DIR}/tessdata/tur.traineddata"
cp "${DL_DIR}/fra.traineddata" "${OUT_DIR}/tessdata/fra.traineddata"
if [[ -d "${WORK_DIR}/stage-arm64/share/tessdata/configs" ]]; then
  mkdir -p "${OUT_DIR}/tessdata/configs"
  cp -R "${WORK_DIR}/stage-arm64/share/tessdata/configs/." "${OUT_DIR}/tessdata/configs/"
fi

echo "Built universal Tesseract: ${OUT_DIR}/bin/tesseract"
"$LIPO" -archs "${OUT_DIR}/bin/tesseract"
echo "Versions: zlib=${ZLIB_VER}, libpng=${LIBPNG_VER}, leptonica=${LEPT_VER}, tesseract=${TESS_VER}, tessdata_fast=${TESSDATA_TAG}"
