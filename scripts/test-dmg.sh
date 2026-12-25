#!/usr/bin/env bash
# Tests a finished disk image: copies the app out of it, runs the self-test, starts the app the way a
# double-click does, and uses the MCP server with the official SDK.
#   bash scripts/test-dmg.sh dist/Maestro-x.y.z-macOS-arm64.dmg [node_modules with @modelcontextprotocol/sdk]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DMG="$1"
SDK="${2:-}"
WORK="$(mktemp -d)"
APP="$WORK/Applications/Maestro.app/Contents/MacOS/Maestro"
export HOME="$WORK/home" MAESTRO_NO_BROWSER=1 MAESTRO_LANG=en
mkdir -p "$HOME" "$WORK/Applications" "$WORK/mnt"
cleanup() { "$APP" quit || true; hdiutil detach -quiet "$WORK/mnt" 2>/dev/null || true; rm -rf "$WORK"; }
trap cleanup EXIT

hdiutil attach -quiet -nobrowse -readonly -mountpoint "$WORK/mnt" "$DMG"
[ -L "$WORK/mnt/Applications" ]
cp -R "$WORK/mnt/Maestro.app" "$WORK/Applications/"
hdiutil detach -quiet "$WORK/mnt"
codesign --verify --deep --strict "$WORK/Applications/Maestro.app"
"$APP" --version
"$APP" selftest

"$APP"                      # no arguments: what a double-click runs
STATE="$HOME/Library/Application Support/Maestro/app.json"
PORT="$(sed -E 's/.*"port": ([0-9]+).*/\1/' "$STATE")"
curl -fsS "http://127.0.0.1:$PORT/api/ping"; echo
"$APP"                      # a second double-click finds the running app
[ "$PORT" = "$(sed -E 's/.*"port": ([0-9]+).*/\1/' "$STATE")" ]
"$APP" quit
[ ! -f "$STATE" ]
if [ -n "$SDK" ]; then node "$ROOT/tests/mcp_client.mjs" "$SDK" "$APP" mcp; fi
echo "The disk image works."
