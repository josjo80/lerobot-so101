#!/bin/bash
# Set up a Wine prefix to run Feetech FD.exe on macOS and map the SO-101
# control boards to COM ports. Safe/idempotent: re-running just refreshes links.
set -euo pipefail

export WINEPREFIX="$HOME/.wine_feetech"
# 32-bit MFC app on 64-bit-only macOS -> need new WOW64. win10 behaves best.
export WINEARCH="win64"
export WINEDEBUG="-all"

WINE_BIN="$(command -v wine64 || command -v wine || true)"
if [ -z "$WINE_BIN" ]; then
  echo "ERROR: wine not found on PATH. Install wine-stable first." >&2
  exit 1
fi
echo "Using wine: $WINE_BIN ($($WINE_BIN --version))"

# Create / init the prefix (first run downloads mono+gecko prompts; --no-... avoids them)
export WINEDLLOVERRIDES="mscoree,mshtml="
if [ ! -d "$WINEPREFIX" ]; then
  echo "Initializing Wine prefix at $WINEPREFIX ..."
  "$WINE_BIN" wineboot --init
fi

# Map the two SO-101 boards to COM3/COM4 (by stable USB serial number).
DOSDEV="$WINEPREFIX/dosdevices"
mkdir -p "$DOSDEV"
map() { # $1 = comN, $2 = /dev node
  if [ -e "$2" ]; then
    ln -sf "$2" "$DOSDEV/$1"
    echo "  $1 -> $2"
  else
    echo "  (skip $1: $2 not present)"
  fi
}
echo "Mapping serial ports:"
map com3 /dev/cu.usbmodem5A460838981
map com4 /dev/cu.usbmodem5A460828931

cat <<EOF

Done. To launch the Feetech tool:
  WINEPREFIX="$WINEPREFIX" "$WINE_BIN" "$(cd "$(dirname "$0")/feetech_fd" && pwd)/FD.exe"

In FD: pick COM3 (arm ...838981) or COM4 (arm ...828931), baud 1000000,
click Open, then Search. Firmware upgrade lives under the Upgrade tab
(Online -> Upgrade). Do NOT unplug power/USB during a flash.
EOF
