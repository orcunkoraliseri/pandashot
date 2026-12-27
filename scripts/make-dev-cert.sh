#!/usr/bin/env bash
set -euo pipefail

IDENTITY="${PANDASHOT_SIGN_IDENTITY:-pdfShot Local Dev}"
LOGIN_KC="${HOME}/Library/Keychains/login.keychain-db"
OPENSSL="/usr/bin/openssl"
SECURITY="/usr/bin/security"

if [[ ! -x "$OPENSSL" ]]; then
  echo "ERROR: $OPENSSL not found." >&2
  exit 1
fi

if [[ ! -f "$LOGIN_KC" ]]; then
  echo "ERROR: Login keychain not found at $LOGIN_KC." >&2
  exit 1
fi

# Idempotency check: skip creation if a valid signing identity already exists.
if "$SECURITY" find-identity -v -p codesigning "$LOGIN_KC" 2>/dev/null | grep -Fq "\"${IDENTITY}\""; then
  echo "Signing identity \"${IDENTITY}\" already exists in ${LOGIN_KC}."
  "$SECURITY" find-identity -v -p codesigning
  exit 0
fi

if "$SECURITY" find-identity -v -p codesigning 2>/dev/null | grep -Fq "\"${IDENTITY}\""; then
  echo "Signing identity \"${IDENTITY}\" already exists in default keychain search list."
  "$SECURITY" find-identity -v -p codesigning
  exit 0
fi

WORK_DIR="$(mktemp -d)"
chmod 700 "$WORK_DIR"
trap 'rm -rf "$WORK_DIR"' EXIT

cat > "${WORK_DIR}/cert.cnf" <<EOF
[req]
distinguished_name = dn
x509_extensions = v3_codesign
prompt = no

[dn]
CN = ${IDENTITY}

[v3_codesign]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
subjectKeyIdentifier = hash
EOF

echo "Generating 2048-bit RSA self-signed code-signing certificate for \"${IDENTITY}\"..."
"$OPENSSL" req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 \
  -config "${WORK_DIR}/cert.cnf" \
  -keyout "${WORK_DIR}/key.pem" \
  -out "${WORK_DIR}/cert.pem"

"$OPENSSL" x509 -in "${WORK_DIR}/cert.pem" -outform DER -out "${WORK_DIR}/cert.cer"

PASS="$("$OPENSSL" rand -hex 16)"
"$OPENSSL" pkcs12 -export \
  -inkey "${WORK_DIR}/key.pem" \
  -in "${WORK_DIR}/cert.pem" \
  -out "${WORK_DIR}/cert.p12" \
  -passout "pass:${PASS}" \
  -name "${IDENTITY}"

echo "Importing certificate and private key into ${LOGIN_KC}..."
"$SECURITY" import "${WORK_DIR}/cert.p12" \
  -k "$LOGIN_KC" \
  -f pkcs12 \
  -P "$PASS" \
  -T /usr/bin/codesign \
  -T /usr/bin/security

echo "Trusting certificate for code signing (macOS may prompt for your password)..."
"$SECURITY" add-trusted-cert -r trustRoot -p codeSign -k "$LOGIN_KC" "${WORK_DIR}/cert.cer"

echo "Current valid code-signing identities:"
"$SECURITY" find-identity -v -p codesigning

cat <<EOF

Done. Temporary private key files have been cleaned up; the key now lives only in your Keychain.
Note: on the first codesign run, macOS may ask whether codesign may access this key.
Click "Always Allow" so rebuilds can sign automatically.
EOF
