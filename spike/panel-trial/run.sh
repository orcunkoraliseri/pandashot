#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_PATH="${SCRIPT_DIR}/build/PandaShotPanelTrial.app"

if [[ ! -d "${APP_PATH}" ]]; then
  "${SCRIPT_DIR}/build.sh"
fi

echo "Launching floating nonactivating NSPanel trial..."
echo "Enter a full-screen app, confirm the panel stays visible at bottom right,"
echo "confirm typing continues in the full-screen app, try '+1', then click 'Quit'."
/usr/bin/open -n "${APP_PATH}"
