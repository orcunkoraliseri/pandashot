#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export JAVA_HOME="${JAVA_HOME:-$HOME/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export PATH="${JAVA_HOME}/bin:${ANDROID_HOME}/platform-tools:${PATH}"

"${ROOT_DIR}/scripts/make-android-keystore.sh"
# shellcheck disable=SC1091
source "$HOME/Library/Application Support/org.pandashot.android/keystore.env"

"${ROOT_DIR}/scripts/build-android.sh"

APK_SRC="${ROOT_DIR}/android/app/build/outputs/apk/release/app-release.apk"
AAB_SRC="${ROOT_DIR}/android/app/build/outputs/bundle/release/app-release.aab"
if [[ ! -f "$APK_SRC" || ! -f "$AAB_SRC" ]]; then
  echo "ERROR: Expected release APK/AAB not found." >&2
  exit 1
fi

BT_DIR="$(find "${ANDROID_HOME}/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n 1)"
"${BT_DIR}/apksigner" verify --verbose "$APK_SRC"

mkdir -p "${ROOT_DIR}/dist-release"
cp "$APK_SRC" "${ROOT_DIR}/dist-release/PandaShot-Android.apk"
cp "$AAB_SRC" "${ROOT_DIR}/dist-release/PandaShot-Android.aab"

echo "=== Packaged Android Release Artifacts ==="
ls -lh "${ROOT_DIR}/dist-release/PandaShot-Android.apk" "${ROOT_DIR}/dist-release/PandaShot-Android.aab"
/usr/bin/shasum -a 256 "${ROOT_DIR}/dist-release/PandaShot-Android.apk" "${ROOT_DIR}/dist-release/PandaShot-Android.aab"
