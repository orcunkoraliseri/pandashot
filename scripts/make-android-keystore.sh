#!/usr/bin/env bash
set -euo pipefail

KEY_DIR="$HOME/Library/Application Support/org.pandashot.android"
KEYSTORE="${KEY_DIR}/release.keystore"
ENV_FILE="${KEY_DIR}/keystore.env"
JAVA_HOME="${JAVA_HOME:-$HOME/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home}"
KEYTOOL="${JAVA_HOME}/bin/keytool"

if [[ ! -x "$KEYTOOL" ]]; then
  echo "ERROR: JDK 17 keytool not found at ${KEYTOOL}" >&2
  exit 1
fi

mkdir -p "$KEY_DIR"
chmod 700 "$KEY_DIR"

if [[ -f "$KEYSTORE" && -f "$ENV_FILE" ]]; then
  echo "Android release keystore already exists at ${KEYSTORE}"
  exit 0
fi

PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"

"$KEYTOOL" -genkeypair \
  -v \
  -keystore "$KEYSTORE" \
  -storetype PKCS12 \
  -keyalg RSA \
  -keysize 2048 \
  -validity 10000 \
  -alias pandashot \
  -storepass "$PASS" \
  -keypass "$PASS" \
  -dname "CN=PandaShot Android Release, OU=PandaShot, O=PandaShot, L=Unknown, ST=Unknown, C=US"

chmod 600 "$KEYSTORE"
cat > "$ENV_FILE" <<EOF
export PANDASHOT_KEYSTORE="${KEYSTORE}"
export PANDASHOT_KEYSTORE_PASS="${PASS}"
export PANDASHOT_KEY_ALIAS="pandashot"
export PANDASHOT_KEY_PASS="${PASS}"
EOF
chmod 600 "$ENV_FILE"

echo "Created local Android release keystore outside git: ${KEYSTORE}"
echo "IMPORTANT: Back up ${KEYSTORE} and ${ENV_FILE} offline so future Android updates keep the same signature."
