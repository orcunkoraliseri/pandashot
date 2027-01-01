#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="${ROOT_DIR}/spike/android-tesseract-work"
OUT_DIR="${ROOT_DIR}/spike/android-tesseract-out"
JNI_SRC="${ROOT_DIR}/android/ocr-jni/pandashot_ocr_jni.cpp"
TARGET_ABI="all"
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
    --jni-src)
      JNI_SRC="$2"
      shift 2
      ;;
    --abi)
      TARGET_ABI="$2"
      shift 2
      ;;
    --verify-only)
      VERIFY_ONLY=1
      shift
      ;;
    *)
      echo "Unknown option: $1" >&2
      echo "Usage: $0 [--work-dir DIR] [--out-dir DIR] [--jni-src FILE] [--abi arm64-v8a|armeabi-v7a|all] [--verify-only]" >&2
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

ANDROID_SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
NDK_HOME="${ANDROID_NDK_HOME:-}"
if [[ -z "$NDK_HOME" && -d "${ANDROID_SDK}/ndk" ]]; then
  NDK_HOME="$(find "${ANDROID_SDK}/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n 1)"
fi
if [[ "$VERIFY_ONLY" -eq 0 && ( -z "$NDK_HOME" || ! -f "${NDK_HOME}/build/cmake/android.toolchain.cmake" ) ]]; then
  echo "ERROR: Android NDK not found under ${ANDROID_SDK}/ndk (set ANDROID_NDK_HOME)." >&2
  exit 1
fi

# Isolate build environment from Homebrew and Miniconda libraries.
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
unset PKG_CONFIG_PATH PKG_CONFIG_LIBDIR CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH \
  LIBRARY_PATH DYLD_LIBRARY_PATH CMAKE_PREFIX_PATH CFLAGS CXXFLAGS LDFLAGS || true

CURL="/usr/bin/curl"
TAR="/usr/bin/tar"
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
mkdir -p "${DL_DIR}" "${SRC_DIR}" "${OUT_DIR}/tessdata"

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

fetch_pinned() {
  local url="$1"
  local dest="$2"
  local expected_sha="$3"
  local name
  name="$(basename "$dest")"

  if [[ -f "$dest" && -s "$dest" ]]; then
    verify_sha256 "$dest" "$expected_sha"
    return 0
  fi

  # Check local repo caches (still SHA-256 verified before acceptance).
  for candidate in \
    "${ROOT_DIR}/spike/tesseract-work/downloads/${name}" \
    "${ROOT_DIR}/src-tauri/resources/tesseract/tessdata/${name}"; do
    if [[ -f "$candidate" && -s "$candidate" ]]; then
      if verify_sha256 "$candidate" "$expected_sha"; then
        cp "$candidate" "$dest"
        return 0
      fi
    fi
  done

  echo "Downloading ${name}..."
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

fetch_pinned "$ZLIB_URL" "${DL_DIR}/zlib-${ZLIB_VER}.tar.gz" "$ZLIB_SHA256"
fetch_pinned "$LIBPNG_URL" "${DL_DIR}/libpng-${LIBPNG_VER}.tar.gz" "$LIBPNG_SHA256"
fetch_pinned "$LEPT_URL" "${DL_DIR}/leptonica-${LEPT_VER}.tar.gz" "$LEPT_SHA256"
fetch_pinned "$TESS_URL" "${DL_DIR}/tesseract-${TESS_VER}.tar.gz" "$TESS_SHA256"
fetch_pinned "$ENG_URL" "${DL_DIR}/eng.traineddata" "$ENG_SHA256"
fetch_pinned "$TUR_URL" "${DL_DIR}/tur.traineddata" "$TUR_SHA256"
fetch_pinned "$FRA_URL" "${DL_DIR}/fra.traineddata" "$FRA_SHA256"

if [[ "$VERIFY_ONLY" -eq 1 ]]; then
  echo "All Android Tesseract download checksums verified."
  exit 0
fi

if [[ ! -f "$JNI_SRC" ]]; then
  echo "ERROR: JNI source not found: ${JNI_SRC}" >&2
  exit 1
fi

extract_if_missing "${DL_DIR}/zlib-${ZLIB_VER}.tar.gz" "${SRC_DIR}/zlib"
extract_if_missing "${DL_DIR}/libpng-${LIBPNG_VER}.tar.gz" "${SRC_DIR}/libpng"
extract_if_missing "${DL_DIR}/leptonica-${LEPT_VER}.tar.gz" "${SRC_DIR}/leptonica"
extract_if_missing "${DL_DIR}/tesseract-${TESS_VER}.tar.gz" "${SRC_DIR}/tesseract"

TOOLCHAIN_FILE="${NDK_HOME}/build/cmake/android.toolchain.cmake"
PREBUILT_BIN="${NDK_HOME}/toolchains/llvm/prebuilt/darwin-x86_64/bin"
READELF="${PREBUILT_BIN}/llvm-readelf"

build_abi() {
  local abi="$1"
  local stage="${WORK_DIR}/stage-${abi}"
  local build_root="${WORK_DIR}/build-${abi}"
  local jni_out_dir="${OUT_DIR}/jniLibs/${abi}"
  mkdir -p "$stage" "$build_root" "$jni_out_dir"

  local clang=""
  local clangxx=""
  local neon_png="off"
  local tess_neon="OFF"
  if [[ "$abi" == "arm64-v8a" ]]; then
    clang="${PREBUILT_BIN}/aarch64-linux-android29-clang"
    clangxx="${PREBUILT_BIN}/aarch64-linux-android29-clang++"
    neon_png="on"
    tess_neon="ON"
  elif [[ "$abi" == "armeabi-v7a" ]]; then
    clang="${PREBUILT_BIN}/armv7a-linux-androideabi29-clang"
    clangxx="${PREBUILT_BIN}/armv7a-linux-androideabi29-clang++"
    neon_png="off"
    tess_neon="OFF"
  else
    echo "ERROR: Unsupported ABI: ${abi}" >&2
    exit 1
  fi

  local common_args=(
    -G Ninja
    "-DCMAKE_MAKE_PROGRAM=${NINJA_BIN}"
    "-DCMAKE_TOOLCHAIN_FILE=${TOOLCHAIN_FILE}"
    "-DANDROID_ABI=${abi}"
    -DANDROID_PLATFORM=android-29
    -DANDROID_STL=c++_static
    -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON
    -DCMAKE_BUILD_TYPE=Release
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
    "-DCMAKE_INSTALL_PREFIX=${stage}"
    "-DCMAKE_PREFIX_PATH=${stage}"
    "-DCMAKE_FIND_ROOT_PATH=${stage}"
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
    -DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=TRUE
    -DPKG_CONFIG_EXECUTABLE=FALSE
    -DBUILD_SHARED_LIBS=OFF
  )

  echo "=== [${abi}] Building zlib ${ZLIB_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/zlib" -B "${build_root}/zlib" "${common_args[@]}" \
    -DZLIB_BUILD_EXAMPLES=OFF
  "$CMAKE_BIN" --build "${build_root}/zlib" --parallel "$JOBS"
  "$CMAKE_BIN" --install "${build_root}/zlib"
  rm -f "${stage}/lib"/libz*.so*

  echo "=== [${abi}] Building libpng ${LIBPNG_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/libpng" -B "${build_root}/libpng" "${common_args[@]}" \
    -DPNG_SHARED=OFF \
    -DPNG_STATIC=ON \
    -DPNG_TESTS=OFF \
    -DPNG_TOOLS=OFF \
    -DPNG_FRAMEWORK=OFF \
    "-DPNG_ARM_NEON=${neon_png}" \
    "-DZLIB_ROOT=${stage}" \
    "-DZLIB_INCLUDE_DIR=${stage}/include" \
    "-DZLIB_LIBRARY=${stage}/lib/libz.a"
  "$CMAKE_BIN" --build "${build_root}/libpng" --parallel "$JOBS"
  "$CMAKE_BIN" --install "${build_root}/libpng"
  rm -f "${stage}/lib"/libpng*.so*

  local png_lib="${stage}/lib/libpng.a"
  if [[ ! -f "$png_lib" ]]; then
    png_lib="${stage}/lib/libpng16.a"
  fi
  if [[ ! -f "$png_lib" ]]; then
    echo "ERROR: static libpng archive not found in ${stage}/lib" >&2
    exit 1
  fi

  echo "=== [${abi}] Building leptonica ${LEPT_VER} ==="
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
  rm -f "${stage}/lib"/liblept*.so*

  local lept_dir="${stage}/lib/cmake/leptonica"
  if [[ ! -d "$lept_dir" ]]; then
    lept_dir="${stage}/cmake"
  fi

  echo "=== [${abi}] Staging NDK cpufeatures shim for Tesseract ==="
  mkdir -p "${stage}/include/ndk_compat" "${stage}/lib/cmake/CpuFeaturesNdkCompat"
  cp "${NDK_HOME}/sources/android/cpufeatures/cpu-features.h" "${stage}/include/ndk_compat/cpu-features.h"
  "$clang" -fPIC -O3 -c "${NDK_HOME}/sources/android/cpufeatures/cpu-features.c" \
    -I"${NDK_HOME}/sources/android/cpufeatures" \
    -o "${build_root}/cpu-features.o"
  "${PREBUILT_BIN}/llvm-ar" rcs "${stage}/lib/libcpufeatures.a" "${build_root}/cpu-features.o"
  cat > "${stage}/lib/cmake/CpuFeaturesNdkCompat/CpuFeaturesNdkCompatConfig.cmake" <<EOF
if(NOT TARGET CpuFeatures::ndk_compat)
  add_library(CpuFeatures::ndk_compat STATIC IMPORTED)
  set_target_properties(CpuFeatures::ndk_compat PROPERTIES
    IMPORTED_LOCATION "${stage}/lib/libcpufeatures.a"
    INTERFACE_INCLUDE_DIRECTORIES "${stage}/include/ndk_compat"
  )
endif()
EOF

  echo "=== [${abi}] Building tesseract ${TESS_VER} ==="
  "$CMAKE_BIN" -S "${SRC_DIR}/tesseract" -B "${build_root}/tesseract" \
    "${common_args[@]}" \
    "-DCpuFeaturesNdkCompat_DIR=${stage}/lib/cmake/CpuFeaturesNdkCompat" \
    "-DHAVE_NEON=${tess_neon}" \
    -DHAVE_SSE4_1=OFF \
    -DHAVE_AVX=OFF \
    -DHAVE_AVX2=OFF \
    -DHAVE_AVX512F=OFF \
    -DHAVE_FMA=OFF \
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
  rm -f "${stage}/lib"/libtesseract*.so*

  local lept_lib="${stage}/lib/libleptonica.a"
  if [[ ! -f "$lept_lib" ]]; then
    lept_lib="$(find "${stage}/lib" -maxdepth 1 -name 'liblept*.a' | head -n 1)"
  fi
  local tess_lib="${stage}/lib/libtesseract.a"
  if [[ ! -f "$tess_lib" ]]; then
    tess_lib="$(find "${stage}/lib" -maxdepth 1 -name 'libtesseract*.a' | head -n 1)"
  fi

  echo "=== [${abi}] Linking libpandashot_ocr.so ==="
  local out_so="${jni_out_dir}/libpandashot_ocr.so"
  "$clangxx" \
    -shared -fPIC -O3 -std=c++17 \
    -static-libstdc++ \
    -Wl,-z,max-page-size=16384 \
    -Wl,--exclude-libs,ALL \
    "-I${stage}/include" \
    "$JNI_SRC" \
    "$tess_lib" \
    "$lept_lib" \
    "$png_lib" \
    "${stage}/lib/libz.a" \
    "${stage}/lib/libcpufeatures.a" \
    -llog -landroid -lm \
    -o "$out_so"

  "${PREBUILT_BIN}/llvm-strip" --strip-unneeded "$out_so"

  echo "=== [${abi}] Verifying ELF alignment and dependencies ==="
  "$READELF" -l "$out_so" | grep 'LOAD'
  "$READELF" -d "$out_so" | grep 'NEEDED' || true
}

if [[ "$TARGET_ABI" == "all" ]]; then
  build_abi "arm64-v8a"
  build_abi "armeabi-v7a"
else
  build_abi "$TARGET_ABI"
fi

cp "${DL_DIR}/eng.traineddata" "${OUT_DIR}/tessdata/eng.traineddata"
cp "${DL_DIR}/tur.traineddata" "${OUT_DIR}/tessdata/tur.traineddata"
cp "${DL_DIR}/fra.traineddata" "${OUT_DIR}/tessdata/fra.traineddata"

echo "Built Android Tesseract JNI libraries in ${OUT_DIR}/jniLibs"
echo "Versions: zlib=${ZLIB_VER}, libpng=${LIBPNG_VER}, leptonica=${LEPT_VER}, tesseract=${TESS_VER}, tessdata_fast=${TESSDATA_TAG}"
