#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export JAVA_HOME="${JAVA_HOME:-$HOME/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export ANDROID_SDK_ROOT="${ANDROID_HOME}"
export ANDROID_NDK_HOME="${ANDROID_NDK_HOME:-$(find "${ANDROID_HOME}/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n 1)}"
export PATH="${JAVA_HOME}/bin:${ANDROID_HOME}/platform-tools:${PATH}"

"${ROOT_DIR}/scripts/build-rust-android.sh"
"${ROOT_DIR}/scripts/build-tesseract-android.sh" --abi all

mkdir -p \
  "${ROOT_DIR}/android/app/src/main/jniLibs/arm64-v8a" \
  "${ROOT_DIR}/android/app/src/main/jniLibs/armeabi-v7a" \
  "${ROOT_DIR}/android/app/src/main/assets/tessdata"

cp "${ROOT_DIR}/spike/android-tesseract-out/jniLibs/arm64-v8a/libpandashot_ocr.so" \
   "${ROOT_DIR}/android/app/src/main/jniLibs/arm64-v8a/libpandashot_ocr.so"
cp "${ROOT_DIR}/spike/android-tesseract-out/jniLibs/armeabi-v7a/libpandashot_ocr.so" \
   "${ROOT_DIR}/android/app/src/main/jniLibs/armeabi-v7a/libpandashot_ocr.so"
cp "${ROOT_DIR}/spike/android-tesseract-out/tessdata/"*.traineddata \
   "${ROOT_DIR}/android/app/src/main/assets/tessdata/"

printf 'sdk.dir=%s\n' "${ANDROID_HOME}" > "${ROOT_DIR}/android/local.properties"

(cd "${ROOT_DIR}/android" && ./gradlew --no-daemon testReleaseUnitTest assembleRelease bundleRelease)
echo "Android release APK and AAB built cleanly."
