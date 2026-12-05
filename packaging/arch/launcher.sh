#!/usr/bin/env bash
set -euo pipefail

PROTON_DIR="/usr/share/steam/compatibilitytools.d/proton-ge-custom-v3"
export STEAM_COMPAT_CLIENT_INSTALL_PATH="${STEAM_COMPAT_CLIENT_INSTALL_PATH:-${HOME}/.local/share/Steam}"
export STEAM_COMPAT_DATA_PATH="${STEAM_COMPAT_DATA_PATH:-${HOME}/.local/share/proton-ge-v3-prefix}"

mkdir -p "${STEAM_COMPAT_DATA_PATH}"
exec "${PROTON_DIR}/proton" "$@"
